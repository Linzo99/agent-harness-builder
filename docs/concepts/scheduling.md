# Scheduling & Timers

> For systems engineers and backend developers managing timed workflows and broadcast messages.

Scheduled messages in Agent Builder are triggered externally by PostgreSQL (`pg_cron` + `pg_net`), ensuring that the application server remains a pure, stateless executor without background polling loops.

## Scheduling Architecture

```mermaid
flowchart TD
    subgraph Creation["1. Creation"]
        A[Wasm Tool / Admin API] -->|schedule_once / POST| B[(agent_scheduled_messages)]
    end

    subgraph Triggering["2. External pg_cron Trigger"]
        C[Supabase pg_cron] -->|Every minute: DELETE ... RETURNING| D[net.http_post]
        D -->|POST /api/v1/scheduler/run| E[FastAPI Endpoint]
    end

    subgraph Execution["3. Execution"]
        E -->|Verify X-Scheduler-Secret| F[Scheduler.fire_job]
        F -->|asyncio.gather| G[BaseChannel.fire_scheduled]
        G --> H[Customer Delivery]
    end

    B -.-> C
```

## Scheduling Modes

| Mode | Trigger Type | Storage & Dispatch | Citation | Delivery Semantics |
|---|---|---|---|---|
| **One-Off Reminders** | `trigger = 'at'` | Row in `agent_scheduled_messages`. Swept every minute by `fire-oneoff-messages` cron job (`DELETE ... RETURNING *`). | `SCHEDULING.md:19-22`, `supabase/05_cron.sql:17-33` | **At-most-once**. Dispatched row is removed immediately upon sweep. |
| **Recurring Broadcasts** | `trigger = 'cron'` | Row in `agent_scheduled_messages` plus dedicated native `pg_cron` job named `agent-sched-<id>`. | `SCHEDULING.md:23-28`, `supabase/03_functions.sql:70-118` | Recurring at specified cron interval (admin-managed). |

## Security & Endpoint Authorization

The firing endpoint `POST /api/v1/scheduler/run` is secured by a shared secret (`app/api/v1/scheduler.py:17-30`):

1. The caller must provide the `X-Scheduler-Secret` header matching `settings.scheduler_secret` (`app/config.py:42`).
2. Supabase Vault securely stores `scheduler_secret` and `scheduler_url` (`SCHEDULING.md:39-44`).
3. If `settings.scheduler_secret` is not configured, the endpoint returns `503 Service Unavailable` (`app/api/v1/scheduler.py:27`).

## Pure Executor Pattern

The backend scheduler (`app/services/cron/scheduler.py:18-80`) does not query or mutate scheduled database rows during execution:
- It receives a batch array of `{agent_id, user_phone, message, channel}` objects.
- It concurrently constructs an isolated `AgentContext` and dispatches each message via `asyncio.gather` (`app/api/v1/scheduler.py:46-50`).
