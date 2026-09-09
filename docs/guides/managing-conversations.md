# Managing Conversations & Human Takeover

> For support operators, business owners, and administrators managing customer conversations.

This guide explains how to inspect conversation logs, manage manual support interventions, and pause or resume automated AI responses for specific customers.

## Goal
Inspect customer dialogue histories and control automated agent pauses for human support intervention.

## Prerequisites
- Supabase JWT token for administrative authentication (`app/api/v1/deps.py:28-44`).
- Target Agent ID (`X-Agent-Id` header).

## 1. Inspecting Conversations and Message History

### List Active Conversations
Retrieve conversation summaries for an agent (`app/api/v1/admin/conversations.py:16`):

```bash
curl -X GET "http://localhost:8000/api/v1/admin/agent/conversations" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

### Get Transcript for a User
Retrieve full message history for a specific customer phone number (`app/api/v1/admin/conversations.py:25`):

```bash
curl -X GET "http://localhost:8000/api/v1/admin/agent/conversations/<USER_PHONE>/messages" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

## 2. Managing Agent Pauses (Human Takeover)

### Automatic Pause on Owner Reply
When an owner manually replies to a customer via a channel interface, the agent automatically sets an intervention pause for `settings.owner_pause_minutes` (default: 10 minutes, `app/config.py:74`).

### Manually Pause an Agent
To explicitly pause the AI for a specific user (`app/api/v1/admin/conversations.py:44`):

```bash
curl -X POST "http://localhost:8000/api/v1/admin/agent/conversations/<USER_PHONE>/pause" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>" \
  -H "Content-Type: application/json" \
  -d '{"minutes": 30}'
```

Returns `204 No Content` on success.

### Check Conversation Pause Status
To inspect whether an agent is paused for a specific user (`app/api/v1/admin/conversations.py:36`):

```bash
curl -X GET "http://localhost:8000/api/v1/admin/agent/conversations/<USER_PHONE>/status" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

### Resume an Agent Manually
To clear any active pause and resume automated processing (`app/api/v1/admin/conversations.py:53`):

```bash
curl -X POST "http://localhost:8000/api/v1/admin/agent/conversations/<USER_PHONE>/resume" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

Returns `204 No Content` on success.

## Troubleshooting

- **Agent still replying during pause**: Check that the `user_phone` parameter matches the exact normalized phone format used by the channel (`app/services/database/conversations.py:15-30`).
- **403 Forbidden**: Ensure that the requesting user owns the agent ID passed in `X-Agent-Id`.
