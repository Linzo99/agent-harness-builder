# Glossary

> For all team members, developers, and platform users.

This glossary defines standard domain terms used across the Agent Builder codebase and documentation.

## Terms

- **Agent**: A tenant-configured AI assistant with a distinct system prompt, model assignment, knowledge base, secrets, and sandboxed tools (`supabase/01_tables.sql:6-15`).
- **Agent Context (`AgentContext`)**: An ephemeral runtime container encapsulating tenant configuration, credentials, conversation history, and workflow state for a single message turn (`app/context.py:22-39`).
- **Base Channel (`BaseChannel`)**: The abstract base class defining the contract for normalising inbound events and dispatching outbound messages across messaging networks (`app/services/channels/base.py:30-87`).
- **Builder Agent**: A dedicated agent interface allowing owners to create, modify, compile, test, and rollback tenant tools and configurations conversationally (`app/services/agent/builder/agent.py:1-120`).
- **Channel Message (`ChannelMessage`)**: A normalised, channel-agnostic data structure representing an inbound communication turn (`app/services/channels/base.py:19-28`).
- **Composio**: A third-party integration platform enabling AI agents to interact with external services like Google Calendar, Gmail, and CRM systems (`app/utils/agent/composio/capability.py`).
- **Human Takeover (Owner Pause)**: An automated or manual state pausing AI replies for a customer when a business owner intervenes, defaulting to 10 minutes (`app/config.py:74`, `app/services/database/conversations.py`).
- **Knowledge Base**: A searchable collection of documents and web sources split into text chunks and indexed via dense vector embeddings in `pgvector` (`supabase/01_tables.sql:47-69`).
- **Model Context Protocol (MCP)**: An open protocol enabling agents to connect to external tool and resource providers over HTTP (`app/services/agent/builder/mcp/server.py:1-60`).
- **One-Off Message**: A scheduled message configured for single execution at a specific timestamp, swept with at-most-once delivery semantics (`SCHEDULING.md:19-22`).
- **Recurring Broadcast**: A cron-scheduled message triggered periodically via PostgreSQL `pg_cron` jobs (`SCHEDULING.md:23-28`).
- **Restic**: A secure, encrypted backup utility used to capture atomic snapshots of tenant workspaces and tool source files (`RESTIC.md:1-87`).
- **Tools SDK (`tools_sdk`)**: The guest Rust library providing serialization, memory allocation, and host bridge functions for tenant WebAssembly modules (`tools_sdk/src/lib.rs:1-163`).
- **WASI Sandbox**: An isolated WebAssembly execution sandbox managed by Wasmtime where tenant tools run without direct host filesystem or socket access (`app/services/wasm/host.py:1-80`).
- **Workflow**: A multi-step guided conversation process tracked via checkpoints in `agent_workflow_state` to ensure deterministic execution across turns (`supabase/01_tables.sql:103-110`, `app/context.py:108-124`).
