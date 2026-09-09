# Observability & Monitoring

> For site reliability engineers and operators monitoring performance, LLM token consumption, and operational events.

Agent Builder provides end-to-end observability across agent execution turns, tool invocations, token utilization, and system errors.

## Key Observability Streams

| Stream | Storage / Destination | Citation | Contents |
|---|---|---|---|
| Token Usage | `public.agent_usage_events` | `supabase/01_tables.sql:130-144` | Per-turn metrics: input tokens, output tokens, cache read/write tokens, total tokens, requests, and tool calls. |
| Audit & System Events | `public.agent_events` | `supabase/01_tables.sql:39-46` | Event type, structured JSON payload, agent ID, and timestamp. |
| Application Logs | Stdout via `structlog` | `app/utils/logger.py:1-40` | Structured JSON log entries with request contexts and error traces. |

## Querying Usage & Analytics via API

The admin API provides endpoints to inspect usage and performance (`app/api/v1/admin/agent/stats.py:20-40`):

### Get Token Usage
```bash
curl -X GET "http://localhost:8000/api/v1/admin/agent/usage" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

### Get Agent Events Stream
```bash
curl -X GET "http://localhost:8000/api/v1/admin/agent/events" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

## Useful SQL Diagnostic Queries

Inspect recent token usage across agents:

```sql
SELECT
  agent_id,
  SUM(total_tokens) AS total_tokens,
  SUM(requests) AS total_requests,
  SUM(tool_calls) AS total_tool_calls
FROM public.agent_usage_events
WHERE ts >= NOW() - INTERVAL '24 hours'
GROUP BY agent_id
ORDER BY total_tokens DESC;
```

Inspect recent failure events:

```sql
SELECT ts, agent_id, type, payload
FROM public.agent_events
WHERE type LIKE '%error%' OR type LIKE '%fail%'
ORDER BY ts DESC
LIMIT 50;
```
