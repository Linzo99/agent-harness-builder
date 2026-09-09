# Concepts

> For software architects, developers, and platform engineers.

This section provides deep dives into the architectural pillars of Agent Builder, explaining system components, execution flows, and isolation boundaries.

## Topics

| Concept | Description |
|---|---|
| [Architecture & Runtime](architecture.md) | Agent execution pipeline, TTL context caching, and background task execution. |
| [Channels](channels.md) | The `BaseChannel` contract, message normalization, and multi-channel routing. |
| [WASI Sandboxing](sandboxing.md) | Isolated tenant execution with Wasmtime, memory allocation, and host bridge functions. |
| [Knowledge Base & RAG](knowledge-base.md) | Vector embeddings, text chunking, and semantic retrieval via PostgreSQL `pgvector`. |
| [Scheduling & Timers](scheduling.md) | External pg_cron triggering, one-off reminders, and recurring broadcasts. |
| [Workflows](workflows.md) | Multi-turn guided state machines and checkpointing in `agent_workflow_state`. |
