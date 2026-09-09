# Agent Builder Documentation

> For developers, operators, and administrators deploying and building on the Agent Builder platform.

Agent Builder is a multi-tenant platform for deploying and running autonomous AI agents connected to real-world messaging channels (such as WhatsApp and web chat). Each tenant runs within an isolated sandbox environment featuring dedicated system prompts, custom WebAssembly tools, pgvector-backed knowledge bases, third-party integrations via Composio and MCP, and externally driven job scheduling.

## System Architecture

```mermaid
flowchart TD
    subgraph Inbound["Inbound Channel Traffic"]
        A[Inbound Webhook] -->|POST /api/v1/channels/:channel/:agent_id| B[Channel Layer]
        B -->|verify_signature| C[BaseChannel.handle_event]
        C -->|Background Task| D[ChannelAgent.process_message]
    end

    subgraph Core["Agent Runtime"]
        D --> E[AgentContext.build]
        E -->|Loads Config & Cache| F[BaseChannelAgent.run]
        F --> G[System Prompt + Channel Suffix]
        F --> H[Knowledge Base RAG]
        F --> I[Sandboxed Wasm Tools]
        F --> J[Composio & MCP Capabilities]
    end

    subgraph External["External Scheduler"]
        K[Supabase pg_cron] -->|POST /api/v1/scheduler/run| L[Scheduler.fire_job]
        L --> M[BaseChannel.fire_scheduled]
    end

    subgraph Storage["Persistence & Isolation"]
        E -.-> N[(Supabase PostgreSQL / pgvector)]
        I -.-> O[volumes/:agent_id/workspace]
    end
```

## Documentation Map

### Audience Entry Points

- **First Deploy**: Read the [Getting Started Guide](getting-started/README.md) to set up your environment, apply database schemas, and run the service.
- **New Engineers**: Read [Core Concepts](concepts/README.md) to understand agent execution lifecycles, WASI sandboxing, and channel abstractions.
- **Feature Developers**: Consult [Developer Guides](guides/README.md) for step-by-step walkthroughs on adding channels, compiling tenant tools, and managing knowledge bases.
- **On-Call & Operators**: Use [Operations](operations/README.md) for deployment procedures, backup and recovery runbooks, and troubleshooting guides.
- **API & Schema Reference**: Explore [Reference](reference/README.md) for exhaustive tables of endpoints, configuration settings, database schemas, and error codes.

### Area Index

| Section | Summary |
|---|---|
| [Getting Started](getting-started/README.md) | Installation, quickstart setup under 10 minutes, and environment configuration. |
| [Concepts](concepts/README.md) | Architectural fundamentals: agent runtime, WASI tool isolation, channels, RAG, and scheduling. |
| [Guides](guides/README.md) | Practical recipes: adding custom channels, writing Rust/Wasm tools, connecting integrations, and managing pauses. |
| [Reference](reference/README.md) | Exhaustive API endpoint tables, configuration variables, database schemas, Wasm SDK details, and error codes. |
| [Operations](operations/README.md) | Production deployments, restic volume backups, system observability, and operational runbooks. |
| [Contributing](contributing.md) | Development setup, test suite execution, code standards, and PR guidelines. |
| [Glossary](glossary.md) | Definitions for domain terms used across the platform. |
