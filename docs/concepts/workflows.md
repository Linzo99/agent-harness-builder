# Workflows

> For developers building multi-turn guided conversations and stateful customer journeys.

Workflows provide structured, multi-step conversation flows that guide users through procedures (such as booking appointments, collecting survey data, or completing intake forms). They maintain checkpoints so conversations can resume smoothly across message turns.

## State Checkpointing Mechanism

```mermaid
sequenceDiagram
    autonumber
    actor User as Customer
    participant Agent as BaseChannelAgent
    participant DB as Supabase (agent_workflow_state)

    User->>Agent: "I want to return an item"
    Agent->>DB: Check for active workflow
    DB-->>Agent: No active flow
    Agent->>Agent: Load return_flow.md workflow skill
    Agent->>DB: set_workflow_status(workflow="returns", step="ask_order_id", data={})
    Agent-->>User: "Sure! What is your order ID?"

    User->>Agent: "ORD-98765"
    Agent->>DB: Read workflow checkpoint
    DB-->>Agent: {workflow: "returns", step: "ask_order_id", data: {}}
    Agent->>DB: set_workflow_status(workflow="returns", step="ask_reason", data={order_id: "ORD-98765"})
    Agent-->>User: "Got order ORD-98765. Why are you returning it?"
```

## Workflow Data Model

Workflow state is persisted per conversation in `public.agent_workflow_state` (`supabase/01_tables.sql:103-110`):

| Column | Type | Constraints | Description |
|---|---|---|---|
| `agent_id` | `uuid` | PK, FK → `agents.id` ON DELETE CASCADE | Owning agent identifier. |
| `user_phone` | `text` | PK | User phone or session identifier. |
| `workflow` | `text` | NOT NULL | Active workflow skill name. |
| `step` | `text` | NOT NULL, default `''` | Current milestone or state within the flow. |
| `data` | `jsonb` | NOT NULL, default `'{}'::jsonb` | Arbitrary key-value payload of collected state. |
| `updated_at` | `timestamptz` | NOT NULL, default `now()` | Timestamp of the last step progression. |

## Injection into Context

When a message is received, `AgentContext.build` retrieves active workflow state (`app/context.py:80`). If present, it injects a `<workflow_status>` block directly into the prompt context (`app/context.py:108-124`):

```xml
<workflow_status>
workflow: returns
step: ask_reason
data: {"order_id": "ORD-98765"}
Resume this flow from the step above. Do not re-ask for anything already in data. Update it with set_workflow_status as you advance, and call clear_workflow_status when the flow is complete.
</workflow_status>
```

## Workflow Storage and Cache

Workflow skill definitions are stored as Markdown documents in `volumes/{agent_id}/workflows/*.md` (`README.md:56`). Parsed workflows are kept in an LRU memory cache capped at 200 entries (`settings.workflow_cache_max_size = 200`, `app/config.py:66`).
