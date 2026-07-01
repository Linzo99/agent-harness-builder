# Agent Builder

**A multi-tenant platform for building and running AI agents that talk to real users on real channels.**

Give each business its own AI agent — a system prompt, a private knowledge base, custom tools it can actually run, third-party integrations, and scheduled messages — then connect it to a channel like WhatsApp and let it hold real conversations. Every tenant runs in an isolated sandbox, so one business's data, tools, and secrets never touch another's.

This repository is the **backend**: the agent runtime, the channel layer, the tool sandbox, and the admin API. It runs headless (drive it over HTTP / MCP) or behind your own dashboard.

---

## What it lets you do

- **Run one AI agent per business** — each with its own prompt, knowledge, tools, secrets, and connected accounts, fully isolated from the others.
- **Talk to users on real channels** — WhatsApp ships out of the box (text, voice notes via speech-to-text, buttons, lists, media, catalogs). A browser web-chat channel is included, and new channels are ~one file to add.
- **Give agents custom tools that actually execute** — per-tenant tools are written in Rust, compiled to WebAssembly, and run in a WASI sandbox with no access to the host, other tenants, or the network beyond an allow-list. Tools can read files, call approved HTTP APIs, use per-tenant secrets, and schedule messages.
- **Ground answers in a knowledge base** — upload documents; the agent retrieves relevant chunks via pgvector semantic search.
- **Connect third-party apps** — Gmail, Google Calendar, and hundreds more through [Composio](https://composio.dev), with the end user executing actions and the owner managing the connections.
- **Schedule messages** — one-off reminders ("text me in 2 hours") or recurring broadcasts (cron), delivered back through the user's channel. Firing is driven externally by the database, not an in-process loop.
- **Build agents conversationally** — a separate *builder* agent edits prompts, writes and compiles tools, inspects logs, and rolls back changes, all through a streaming chat endpoint.
- **Pause the AI for a human** — when a business owner replies manually, the agent steps back for a configurable window.

---

## How it works

```
INBOUND MESSAGE
└── POST /api/v1/channels/{channel}/{agent_id}
      └── verify_signature() → channel registry → BaseChannel.handle_event()
            └── WhatsAppChannel._handle_message()   [background task]

AGENT PIPELINE  (per message)
├── AgentContext.build()        TTL-cached: agent config, secrets, connections
├── BaseChannelAgent.run()
│     ├── get_instructions()    system prompt + channel-specific suffix
│     ├── get_base_tools()      knowledge search (if a KB exists)
│     ├── _build_wasm_tools()   per-tenant Rust/Wasm tools (LRU-cached, hot-reloaded)
│     ├── get_channel_tools()   schedule_once, channel outputs, …
│     └── get_capabilities()    workflows + Composio + MCP servers
└── MessageService.save()       [background task]

BUILDER AGENT  (owner-facing)
└── POST /api/v1/admin/agent/chat        streaming (Vercel AI protocol)
      ├── file editing + shell in the tenant's crate
      ├── Wasm build tools (build / test / rollback / checkout)
      └── Composio (owner connects integrations)

SCHEDULER  (external firing)
└── Supabase pg_cron sweeps due jobs → POST /api/v1/scheduler/run
      └── Scheduler.fire_job() → channel.fire_scheduled()

PER TENANT
└── volumes/{agent_id}/
      ├── tool/         Rust crate + compiled tools.wasm
      ├── workspace/    runtime file storage (preopened as /workspace)
      └── workflows/    Markdown capability files
```

Two design ideas do most of the work:

- **Channels are pluggable and stateless.** Everything the platform sends or receives passes through a `BaseChannel` implementation registered by name. The agent core never knows which channel it's on; a channel supplies its own prompt suffix, output tools, signature verification, and scheduled-delivery logic.
- **Tenant tools are sandboxed WebAssembly.** A tenant's tools are a single Rust binary compiled to `wasm32-wasip1` and executed by a `WasmHost` over a stdin/stdout JSON protocol. The sandbox sees only that tenant's `/workspace` and injected secrets — never the host filesystem, host env, or other tenants.

---

## Stack

- **[FastAPI](https://fastapi.tiangolo.com)** — HTTP layer and lifespan management
- **[pydantic-ai](https://ai.pydantic.dev)** — agent framework: capabilities, toolsets, streaming
- **[Supabase](https://supabase.com) / PostgreSQL** — all persistent state, plus `pgvector` (RAG), `pg_cron` + `pg_net` (scheduling), and RLS
- **[Wasmtime](https://wasmtime.dev)** — WASI sandbox for per-tenant Rust tools
- **[Composio](https://composio.dev)** — third-party integrations
- **cachetools** — bounded TTL/LRU caches (agent context, Wasm modules, workflows, tool schemas)

---

## Quickstart

**Prerequisites:** Python 3.11+, [uv](https://docs.astral.sh/uv/), and Rust + `cargo` (only needed to build tenant Wasm tools). A Supabase project provides the database.

```bash
git clone https://github.com/Linzo99/agent-builder.git
cd agent-builder
uv sync

cp .env.example .env      # then fill in the values (see comments in the file)
```

Set up the database by applying the SQL in [`supabase/`](supabase/) to your project (tables, views, functions, RLS policies, cron). See [`supabase/README.md`](supabase/README.md).

Run it:

```bash
uv run uvicorn app.main:app --reload --port 8000
```

`http://localhost:8000/health` should return `{"status": "ok"}`. In `ENVIRONMENT=development`, interactive API docs are served at `/docs`.

Run the tests:

```bash
uv run --extra dev pytest -q
```

---

## Extending

### Add a channel

1. Create `app/services/channels/{name}/channel.py` implementing `BaseChannel` (`handle_event`, `get_instructions_suffix`, `fire_scheduled`, and optionally `verify_signature` / `resolve_account_ref`).
2. Optionally add a `{name}/agent.py` subclassing `BaseChannelAgent` for custom output types or tools.
3. Register it in `app/main.py`: `registry.register(MyChannel, MyChannelAgent)`.

Inbound events then arrive at `POST /api/v1/channels/{name}/{agent_id}`. Synchronous channels (e.g. browser chat) can return the reply straight from `handle_event` — the endpoint passes it through.

### Add a tenant tool

Tenant tools live in `volumes/{agent_id}/tool/` as a Rust crate and are compiled + deployed with `scripts/build_customer_tool.sh {agent_id}`. Write a handler, declare its JSON schema in `tools.json`, rebuild — the platform hot-reloads the new module on the next message. See the tooling under `tools_sdk/` and `scripts/`.

---

## Configuration

`.env.example` documents the keys needed to boot. Everything else has a sane default in [`app/config.py`](app/config.py); useful knobs:

| Variable | Default | Description |
|---|---|---|
| `AGENT_CACHE_TTL` | `30` | Agent config/secrets cache TTL (seconds) |
| `AGENT_CACHE_MAX_SIZE` | `50` | Max cached tenants |
| `WASM_MAX_MODULES` | `50` | Compiled Wasm module LRU cap |
| `WORKFLOW_CACHE_MAX_SIZE` | `200` | Workflow capability LRU cap |
| `HISTORY_LIMIT` | `20` | Conversation turns passed to the LLM |
| `OWNER_PAUSE_MINUTES` | `10` | AI pause after an owner's manual reply |

More on subsystems: [`SCHEDULING.md`](SCHEDULING.md) (how firing works) and [`CLAUDE.md`](CLAUDE.md) (architecture notes).

---

## License

[MIT](LICENSE) © 2026 Linzo99
