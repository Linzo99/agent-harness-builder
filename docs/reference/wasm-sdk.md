# WebAssembly SDK Reference

> For Rust developers building sandboxed tools using the `tools_sdk` crate.

This page documents the guest Rust SDK interface (`tools_sdk/src/lib.rs`), protocol types, host bridge functions, and runtime execution helpers.

## Protocol Data Structures

| Type | Definition | Citation | Description |
|---|---|---|---|
| `Request` | `struct Request { pub tool: String, pub params: Value }` | `tools_sdk/src/lib.rs:10-15` | Incoming tool invocation payload read from stdin. |
| `Response` | `enum Response { Ok { success: bool, result: Value }, Err { success: bool, error: String } }` | `tools_sdk/src/lib.rs:17-22` | Output payload written to stdout. |

## SDK Functions

| Function | Signature | Citation | Description |
|---|---|---|---|
| `ok` | `fn ok(result: Value) -> Response` | `tools_sdk/src/lib.rs:24-26` | Construct a successful tool execution response. |
| `err` | `fn err(msg: impl Into<String>) -> Response` | `tools_sdk/src/lib.rs:28-30` | Construct an error tool execution response. |
| `alloc` | `extern "C" fn alloc(size: u32) -> u32` | `tools_sdk/src/lib.rs:48-53` | Exported memory allocator enabling the host runtime to write bridge responses into guest memory. |
| `http` | `fn http(method: &str, url: &str, headers: Value, body: &str) -> Value` | `tools_sdk/src/lib.rs:57-68` | Dispatches outbound HTTP requests through the host bridge (`host_http`). |
| `schedule_once` | `fn schedule_once(message: &str, delay_minutes: u64) -> Result<String, String>` | `tools_sdk/src/lib.rs:93-95` | Schedules a one-off message to the current conversation user after `delay_minutes`. |
| `schedule_once_to` | `fn schedule_once_to(message: &str, delay_minutes: u64, to: &str) -> Result<String, String>` | `tools_sdk/src/lib.rs:98-100` | Schedules a one-off message to an explicit phone number `to` after `delay_minutes`. |
| `run` | `fn run<F: FnOnce(Request) -> Response>(handler: F)` | `tools_sdk/src/lib.rs:105-130` | Top-level dispatcher reading JSON from stdin, executing the handler closure, and writing JSON to stdout. |

## Host Bridge Imports

The guest module imports host bridge functions from the `"host"` namespace (`tools_sdk/src/lib.rs:40-44`):

```rust
#[link(wasm_import_module = "host")]
extern "C" {
    fn host_http(ptr: u32, len: u32) -> u64;
    fn host_schedule(ptr: u32, len: u32) -> u64;
}
```

The returned `u64` encodes both the memory pointer (high 32 bits) and buffer length (low 32 bits) pointing to the serialized JSON response payload (`tools_sdk/src/lib.rs:63-64`).
