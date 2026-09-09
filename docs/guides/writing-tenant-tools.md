# Writing Tenant Tools

> For Rust developers authoring custom, sandboxed business logic tools for agents.

Tenant tools allow AI agents to perform real operations—such as querying customer databases, executing refunds, making outbound HTTP requests, and scheduling reminders—within a secure WebAssembly sandbox.

## Goal
Create, test, and compile a custom Rust tool for an agent and register its JSON schema.

## Prerequisites
- Rust stable and the `wasm32-wasip1` target installed (`rustup target add wasm32-wasip1`).
- Target agent created (e.g. `volumes/<agent_id>/`).

## Step 1: Tool Directory Structure

Tenant tools reside under `volumes/<agent_id>/tool/` (`README.md:54`):

```text
volumes/<agent_id>/
├── tool/
│   ├── Cargo.toml
│   ├── src/
│   │   └── main.rs
│   └── tools.json
└── workspace/
    └── store.db
```

## Step 2: Implement the Rust Tool

In `volumes/<agent_id>/tool/src/main.rs`, use `tools_sdk` (`tools_sdk/src/lib.rs:1-30`) to dispatch commands:

```rust
use tools_sdk::{ok, err, run, Value};
use rusqlite::Connection;

fn get_order_status(params: Value) -> tools_sdk::Response {
    let order_id = match params.get("order_id").and_then(|v| v.as_str()) {
        Some(id) => id,
        None => return err("Missing required parameter: order_id"),
    };

    // Access SQLite database in the isolated workspace
    let conn = match Connection::open("/workspace/store.db") {
        Ok(c) => c,
        Err(e) => return err(format!("Failed to open workspace db: {e}")),
    };

    let mut stmt = match conn.prepare("SELECT status FROM orders WHERE id = ?1") {
        Ok(s) => s,
        Err(e) => return err(format!("DB query failed: {e}")),
    };

    let status: Result<String, _> = stmt.query_row([order_id], |row| row.get(0));
    match status {
        Ok(st) => ok(serde_json::json!({ "order_id": order_id, "status": st })),
        Err(_) => err(format!("Order {order_id} not found")),
    }
}

fn main() {
    run(|req| match req.tool.as_str() {
        "get_order_status" => get_order_status(req.params),
        other => err(format!("Unknown tool: {other}")),
    });
}
```

## Step 3: Declare the Tool Schema (`tools.json`)

In `volumes/<agent_id>/tool/tools.json`, define the tool schema for the LLM (`README.md:119`):

```json
[
  {
    "name": "get_order_status",
    "description": "Look up an order status by order ID.",
    "parameters": {
      "type": "object",
      "properties": {
        "order_id": {
          "type": "string",
          "description": "The unique order identifier (e.g. ORD-1234)"
        }
      },
      "required": ["order_id"]
    }
  }
]
```

## Step 4: Compile and Deploy the Tool

Run the tool build script (`scripts/build_customer_tool.sh:1-120`):

```bash
./scripts/build_customer_tool.sh <agent_id>
```

This compiles the crate using Cargo with `--target wasm32-wasip1 --release` and places the output at `volumes/<agent_id>/tool/tools.wasm`.

## Step 5: Verification

The platform automatically detects the new module mtime on the next conversation turn and reloads it without server restart (`app/services/wasm/host.py:16-17`). Test the tool by sending a message that prompts the agent to use it:

```bash
curl -X POST "http://localhost:8000/api/v1/channels/web/<agent_id>" \
  -H "Content-Type: application/json" \
  -d '{"sender_id": "user1", "message_text": "Check status of order ORD-1234"}'
```

## Troubleshooting

- **Tool compilation error**: Verify that the `wasm32-wasip1` target is installed via `rustup target add wasm32-wasip1`.
- **Runtime error `/workspace/store.db not found`**: Ensure file paths use `/workspace/` prefix inside the sandbox (`app/services/wasm/host.py:8-9`).
