# WASI Sandboxing

> For developers writing custom tools and security engineers reviewing isolation boundaries.

Tenant custom tools are compiled into WebAssembly (`wasm32-wasip1`) binaries and executed inside a strict Wasmtime WASI sandbox. This architecture guarantees strong multi-tenant security: tools have no direct access to the host environment, other tenants' files, or raw network sockets.

## Sandbox Architecture

```mermaid
sequenceDiagram
    autonumber
    participant Agent as BaseChannelAgent
    participant Host as WasmHost (Python)
    participant Engine as Wasmtime Runtime
    participant Module as Tenant Tool (Wasm)
    participant FS as volumes/:agent_id/workspace

    Agent->>Host: execute(tool, params, secrets, sender)
    Host->>Engine: Instantiate module with WasiSandboxConfig
    Note over Host,Engine: Preopen /workspace & wire stdin/stdout
    Host->>Module: Write stdin {"tool": "...", "params": {...}}
    Module->>FS: Access SQLite / files under /workspace
    opt Host Bridge Call
        Module->>Host: host_http(ptr, len) or host_schedule(ptr, len)
        Host-->>Module: Return response bytes via exported alloc()
    end
    Module-->>Host: Write stdout {"success": true, "result": {...}}
    Host-->>Agent: Parsed tool result JSON
```

## Security & Isolation Controls

| Mechanism | Implementation | Citation | Description |
|---|---|---|---|
| Filesystem Isolation | Preopened `/workspace` | `app/services/wasm/host.py:8-9`, `app/services/wasm/config.py:18` | Tools can only read/write files within `volumes/{agent_id}/workspace/`. The host root is inaccessible. |
| Network Isolation | No raw sockets | `tools_sdk/src/lib.rs:33-38`, `app/services/wasm/host_http.py:12` | Outbound HTTP requests must route through the host's `host_http` bridge function with a 15s timeout (`app/config.py:51`). |
| Execution Timeout | 30 seconds | `app/config.py:50`, `app/services/wasm/host.py:146` | Tool invocations exceeding 30s are terminated. |
| Worker Concurrency | 4 threads | `app/config.py:54`, `app/services/wasm/host.py:39` | ThreadPoolExecutor limits concurrent Wasm executions. |
| Memory Allocation | Exported `alloc` | `tools_sdk/src/lib.rs:48-53` | Host writes bridge responses into guest-allocated buffers. |

## Communication Protocol

The host communicates with the guest Wasm module via standard I/O streams using JSON encoding (`app/services/wasm/host.py:3-6`):

### Stdin (Request)
```json
{
  "tool": "get_order_status",
  "params": {
    "order_id": "ORD-1234"
  }
}
```

### Stdout (Success Response)
```json
{
  "success": true,
  "result": {
    "status": "shipped",
    "tracking_number": "TRK-98765"
  }
}
```

### Stdout (Error Response)
```json
{
  "success": false,
  "error": "Order ORD-1234 not found"
}
```

## Hot Reloading & Module Caching

Compiled WebAssembly modules are cached in an `LRUCache(maxsize=50)` (`app/config.py:55`, `app/services/wasm/host.py:50`). When a tool is recompiled, the file's modification time (`mtime`) changes, triggering automatic recompilation and cache update on the next execution without restarting the server.
