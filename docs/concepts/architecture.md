# Architecture & Runtime

> For backend engineers and systems architects.

The Agent Builder runtime executes AI agents per tenant with multi-level isolation, bounded caching, and asynchronous background processing.

## Message Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor User as Channel User
    participant EP as Channels API (/api/v1/channels)
    participant BC as BaseChannel Implementation
    participant CTX as AgentContext
    participant BCA as BaseChannelAgent
    participant WASM as WasmHost (Sandboxed)
    participant DB as Supabase DB

    User->>EP: Inbound webhook POST
    EP->>BC: verify_signature(agent_id, headers, body)
    EP->>BC: handle_event(agent_id, event)
    Note over BC: Dispatched via @ThreadHelper.background
    BC->>CTX: AgentContext.build(agent_id, sender, channel)
    CTX->>DB: Fetch agent config, secrets, history (limit 20)
    BC->>BCA: process_message(msg, ctx)
    BCA->>WASM: Execute custom tools (if invoked)
    WASM-->>BCA: Tool result JSON
    BCA-->>BC: Final response
    BC->>User: Deliver reply (e.g. WhatsApp API)
    BC->>DB: MessageService.save() [background]
```

## Core Architectural Patterns

### 1. Per-Message Context Building & Caching
For every inbound turn or scheduled fire, an `AgentContext` object is constructed (`app/context.py:62-105`). To minimize database queries while guaranteeing rapid updates, tenant configurations and secrets are cached in memory using a bounded `TTLCache`:

| Cache | Size | TTL | Citation | Description |
|---|---|---|---|---|
| `AgentContext._cache` | 50 entries | 30s | `app/config.py:63-64`, `app/context.py:42-45` | Caches agent configuration, secrets, and integration metadata. |
| `WasmHost._lru` | 50 modules | LRU / mtime | `app/config.py:55`, `app/services/wasm/host.py:50` | Caches compiled Wasm modules, invalidating automatically when file mtime changes. |
| Workflow cache | 200 entries | LRU / mtime | `app/config.py:66`, `app/utils/agent/skills.py:23` | Caches parsed workflow skill files. |
| Tools schema cache | 500 entries | LRU / mtime | `app/config.py:68`, `app/utils/agent/build.py:27` | Caches tool JSON schema definitions. |

When an agent's configuration is modified via the admin API, `AgentContext.invalidate_cache(agent_id)` is invoked to force immediate cache eviction (`app/context.py:57-59`).

### 2. Asynchronous Fire-and-Forget Execution
Channel ingestion endpoints must acknowledge webhooks quickly to avoid timeouts from external providers. Non-blocking operations use the `@ThreadHelper.background` decorator:

- `WhatsAppChannel._handle_message` (`app/services/channels/whatsapp/channel.py:44`)
- `MessageService.save` (`app/services/database/messages.py:21`)
- `EventService.log` (`app/services/database/events.py:16`)
- `Communicator.indicate_typing` (`app/services/channels/whatsapp/utils/client.py:121`)

### 3. Human Takeover (Owner Pause)
When a business owner manually replies to a customer via an external channel interface, the automated agent pauses for `settings.owner_pause_minutes` (default: 10 minutes, `app/config.py:74`). Subsequent messages within this window are logged to the database but not processed by the LLM (`app/context.py:93`).
