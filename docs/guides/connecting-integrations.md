# Connecting Integrations

> For developers and administrators connecting third-party services and Model Context Protocol (MCP) servers to agents.

This guide explains how to integrate external APIs via [Composio](https://composio.dev) (for apps like Google Calendar, Gmail, Slack) and how to configure custom HTTP MCP servers.

## Goal
Connect third-party tools to an agent via Composio or custom MCP server configurations.

## Prerequisites
- Administrative credentials for Supabase JWT authentication (`app/api/v1/deps.py:28-44`).
- A configured `COMPOSIO_API_KEY` in `.env` if using Composio integrations (`app/config.py:37`).

## 1. Connecting Composio Integrations

Composio enables agents to execute actions on behalf of connected users or businesses (`app/utils/agent/composio/capability.py`).

### Execution vs Management Mode

| Mode | Capability Setting | Citation | Context |
|---|---|---|---|
| Channel Agent | `manage_connection=False` | `CLAUDE.md:47` | End-users execute authorized actions (e.g. create a calendar event). |
| Builder Agent | `manage_connection=True` | `CLAUDE.md:48` | Agent owner connects and authorizes accounts. |

### Webhook Handling for Composio

Inbound callbacks for authentication flows are handled at (`app/api/v1/webhook.py:15`):

```bash
POST /api/v1/webhook/{agent_id}/{integration}
```

## 2. Configuring Custom MCP Servers

Agents can connect to remote Model Context Protocol (MCP) servers to discover and invoke tools over HTTP (`app/api/v1/admin/mcp_servers.py:34-75`).

### Register an MCP Server

Send a request to the admin API:

```bash
curl -X POST "http://localhost:8000/api/v1/admin/agent/mcp-servers" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "crm-tools",
    "url": "https://crm.example.com/mcp",
    "auth_type": "bearer",
    "auth_secret": "secret-crm-token",
    "description": "Customer Relationship Management tools"
  }'
```

Supported `auth_type` options (`supabase/01_tables.sql:181-182`):
- `none`
- `bearer`
- `api_key`
- `header`

### List Configured MCP Servers

```bash
curl -X GET "http://localhost:8000/api/v1/admin/agent/mcp-servers" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

### Delete an MCP Server

```bash
curl -X DELETE "http://localhost:8000/api/v1/admin/agent/mcp-servers/<SERVER_ID>" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

Returns `204 No Content` on successful deletion (`app/api/v1/admin/mcp_servers.py:68`).

## Troubleshooting

- **401 Unauthorized**: Ensure the Supabase JWT token is valid and passed in the `Authorization: Bearer` header.
- **403 Forbidden**: Confirm that the user identified in the JWT owns the agent specified in `X-Agent-Id` (`app/api/v1/deps.py:68-69`).
