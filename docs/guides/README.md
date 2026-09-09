# Developer & Operator Guides

> For engineers extending Agent Builder and operators managing day-to-day capabilities.

This section contains step-by-step task guides for implementing new communication channels, authoring sandboxed Rust tools, connecting external services, and managing conversations.

## Task Guides

| Guide | Goal | Prerequisites |
|---|---|---|
| [Adding a Channel](adding-a-channel.md) | Implement and register a new messaging channel adapter. | Familiarity with `BaseChannel` interface. |
| [Writing Tenant Tools](writing-tenant-tools.md) | Build and compile sandboxed WebAssembly tools in Rust. | Rust toolchain with `wasm32-wasip1` installed. |
| [Connecting Integrations](connecting-integrations.md) | Link external apps via Composio or configure custom MCP servers. | Composio API key or accessible MCP server URL. |
| [Managing Conversations](managing-conversations.md) | Pause automated replies, resume agents, and inspect message logs. | Supabase admin authentication. |
| [Managing Knowledge Bases](managing-knowledge.md) | Create knowledge bases, upload documents, and trigger re-indexing. | Gemini embedding API key configured. |
