use serde_json::Value;
use std::fs;
use std::io::Write;
use tools_sdk::{err, http, ok, run, safe_filename, secret, workspace_path, Response};

fn write_file(params: &Value) -> Response {
    let filename = match params["filename"].as_str().map(safe_filename) {
        Some(Ok(f)) => f,
        Some(Err(e)) => return e,
        None => return err("'filename' param is required"),
    };
    let content = match params["content"].as_str() {
        Some(c) => c,
        None => return err("'content' param is required"),
    };
    match fs::write(workspace_path(filename), content) {
        Ok(_) => ok(serde_json::json!({ "written": true })),
        Err(e) => err(format!("write error: {e}")),
    }
}

fn save_note(params: &Value) -> Response {
    let note = match params["note"].as_str() {
        Some(n) if !n.is_empty() => n,
        _ => return err("'note' param is required"),
    };
    let path = workspace_path("notes.txt");
    match fs::OpenOptions::new().create(true).append(true).open(&path) {
        Ok(mut f) => match writeln!(f, "{note}") {
            Ok(_) => ok(serde_json::json!({ "saved": true })),
            Err(e) => err(format!("write error: {e}")),
        },
        Err(e) => err(format!("open error: {e}")),
    }
}

fn get_notes(_params: &Value) -> Response {
    match fs::read_to_string(workspace_path("notes.txt")) {
        Ok(s) => ok(serde_json::json!({ "notes": s })),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => ok(serde_json::json!({ "notes": "" })),
        Err(e) => err(format!("read error: {e}")),
    }
}

fn fetch_auth(params: &Value) -> Response {
    let url = match params["url"].as_str() {
        Some(u) if !u.is_empty() => u,
        _ => return err("'url' param is required"),
    };
    let token = match secret("API_KEY") {
        Some(t) => t,
        None => return err("API_KEY secret is not configured"),
    };
    let headers = serde_json::json!({ "Authorization": format!("Bearer {token}") });
    let resp = http("GET", url, headers, "");
    if let Some(e) = resp.get("error").and_then(|e| e.as_str()) {
        return err(format!("http error: {e}"));
    }
    ok(resp)
}

fn main() {
    run(|tool, params| match tool {
        "write_file" => write_file(params),
        "save_note"  => save_note(params),
        "get_notes"  => get_notes(params),
        "fetch_auth" => fetch_auth(params),
        unknown      => err(format!("unknown tool: {unknown}")),
    });
}
