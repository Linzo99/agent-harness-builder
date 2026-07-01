use std::io::{self, Read, Write};

pub use serde_json::{self, Value};
use serde::{Deserialize, Serialize};

// ---------------------------------------------------------------------------
// Protocol types
// ---------------------------------------------------------------------------

#[derive(Deserialize)]
pub struct Request {
    pub tool: String,
    #[serde(default)]
    pub params: Value,
}

#[derive(Serialize)]
#[serde(untagged)]
pub enum Response {
    Ok  { success: bool, result: Value },
    Err { success: bool, error: String },
}

pub fn ok(result: Value) -> Response {
    Response::Ok { success: true, result }
}

pub fn err(msg: impl Into<String>) -> Response {
    Response::Err { success: false, error: msg.into() }
}

// ---------------------------------------------------------------------------
// Host HTTP bridge
//
// wasip1 has no outbound sockets — the host provides HTTP. A JSON request is
// passed through linear memory; the host writes the JSON response back into a
// buffer it allocates via the exported `alloc` below.
// ---------------------------------------------------------------------------

#[link(wasm_import_module = "host")]
extern "C" {
    fn host_http(ptr: u32, len: u32) -> u64;
    fn host_schedule(ptr: u32, len: u32) -> u64;
}

/// Allocator exported for the host to use when handing back the HTTP response.
#[no_mangle]
pub extern "C" fn alloc(size: u32) -> u32 {
    let mut buf: Vec<u8> = Vec::with_capacity(size as usize);
    let ptr = buf.as_mut_ptr() as usize as u32;
    std::mem::forget(buf); // freed when the wasm instance is torn down after the call
    ptr
}

/// Perform an outbound HTTP request via the host.
/// Returns `{"status": u16, "headers": {...}, "body": "..."}` or `{"error": "..."}`.
pub fn http(method: &str, url: &str, headers: Value, body: &str) -> Value {
    let req = serde_json::json!({
        "method": method, "url": url, "headers": headers, "body": body,
    });
    let bytes = serde_json::to_vec(&req).unwrap();
    let packed = unsafe { host_http(bytes.as_ptr() as usize as u32, bytes.len() as u32) };
    let ptr = (packed >> 32) as usize;
    let len = (packed & 0xFFFF_FFFF) as usize;
    let resp = unsafe { std::slice::from_raw_parts(ptr as *const u8, len) };
    serde_json::from_slice(resp)
        .unwrap_or_else(|e| serde_json::json!({ "error": format!("bad host response: {e}") }))
}

// ---------------------------------------------------------------------------
// Schedule helpers
//
// The host receives the JSON, stores it in SQLite, and fires the message later.
// customer_id and user_id are injected by the host — the tool never sees them.
// ---------------------------------------------------------------------------

fn _schedule(req: Value) -> Result<String, String> {
    let bytes  = serde_json::to_vec(&req).unwrap();
    let packed = unsafe { host_schedule(bytes.as_ptr() as usize as u32, bytes.len() as u32) };
    let ptr    = (packed >> 32) as usize;
    let len    = (packed & 0xFFFF_FFFF) as usize;
    let resp   = unsafe { std::slice::from_raw_parts(ptr as *const u8, len) };
    let val: Value = serde_json::from_slice(resp)
        .unwrap_or_else(|_| serde_json::json!({ "error": "bad host response" }));
    if val.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
        Ok(val.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string())
    } else {
        Err(val.get("error").and_then(|v| v.as_str()).unwrap_or("schedule failed").to_string())
    }
}

/// Schedule a one-shot message to the current conversation user, delivered in `delay_minutes`.
pub fn schedule_once(message: &str, delay_minutes: u64) -> Result<String, String> {
    _schedule(serde_json::json!({ "message": message, "delay_minutes": delay_minutes }))
}

/// Schedule a one-shot message to a specific phone number (e.g. a third-party recipient).
pub fn schedule_once_to(message: &str, delay_minutes: u64, to: &str) -> Result<String, String> {
    _schedule(serde_json::json!({ "message": message, "delay_minutes": delay_minutes, "to": to }))
}

// ---------------------------------------------------------------------------
// Workspace helpers
// ---------------------------------------------------------------------------

pub const WORKSPACE: &str = "/workspace";

pub fn workspace_path(filename: &str) -> String {
    format!("{WORKSPACE}/{filename}")
}

/// Rejects path traversal — filenames must be plain with no separators or `..`.
pub fn safe_filename(filename: &str) -> Result<&str, Response> {
    if filename.is_empty() || filename.contains('/') || filename.contains("..") {
        Err(err("'filename' must be a plain filename with no path separators"))
    } else {
        Ok(filename)
    }
}

// ---------------------------------------------------------------------------
// Secrets
// ---------------------------------------------------------------------------

/// Read a platform-injected secret from the WASI environment.
/// The LLM/agent only sees the name, never the value.
pub fn secret(name: &str) -> Option<String> {
    std::env::var(name).ok()
}

// ---------------------------------------------------------------------------
// Conversation context
// ---------------------------------------------------------------------------

/// The ID of the user in the current conversation, injected by the platform.
/// Use this instead of asking the LLM to supply a user identifier —
/// the platform already knows who is talking. Returns None when run outside a
/// conversation (e.g. during tool testing).
pub fn current_user() -> Option<String> {
    std::env::var("USER_ID").ok().filter(|s| !s.is_empty())
}

// ---------------------------------------------------------------------------
// Entry point helper
// ---------------------------------------------------------------------------

/// Read a tool request from stdin, invoke `dispatcher`, write the response to stdout.
/// `main()` in every customer crate boils down to calling this.
pub fn run<F>(dispatcher: F)
where
    F: Fn(&str, &Value) -> Response,
{
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap_or(0);

    let response = match serde_json::from_str::<Request>(&input) {
        Ok(req) => dispatcher(req.tool.as_str(), &req.params),
        Err(e)  => err(format!("invalid request: {e}")),
    };

    let out = serde_json::to_string(&response).expect("serialise");
    io::stdout().write_all(out.as_bytes()).expect("write stdout");
}
