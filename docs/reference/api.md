# API Reference

> For developers and integration engineers calling the Agent Builder HTTP interface.

This page specifies all REST, streaming, and webhook endpoints provided by the platform.

## Base Endpoints

| Method | Path | Auth | Status | Citation | Description |
|---|---|---|---|---|---|
| `GET` | `/health` | None | `200` | `app/main.py:84` | Health check endpoint returning platform status. |
| `POST` | `/api/v1/channels/{channel}/{agent_id}` | Channel Signature | `200` | `app/api/v1/channels.py:13` | Inbound webhook dispatch for messaging channels. |
| `POST` | `/api/v1/scheduler/run` | `X-Scheduler-Secret` | `200` | `app/api/v1/scheduler.py:32` | Reserved batch execution endpoint called by Supabase pg_cron. |
| `POST` | `/api/v1/webhook/{agent_id}/{integration}` | Integration Secret | `200` | `app/api/v1/webhook.py:15` | Third-party integration webhook endpoint (e.g. Composio). |

## Admin API: Agents

| Method | Path | Auth | Status | Citation | Description |
|---|---|---|---|---|---|
| `GET` | `/api/v1/admin/agent` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/agent/__init__.py:62` | Fetch current agent configuration and status. |
| `GET` | `/api/v1/admin/agent/models` | Supabase JWT | `200` | `app/api/v1/admin/agent/__init__.py:68` | List available LLM model identifiers. |
| `POST` | `/api/v1/admin/agents` | Supabase JWT | `201` | `app/api/v1/admin/agent/__init__.py:73` | Provision a new agent tenant. |
| `PATCH` | `/api/v1/admin/agent` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/agent/__init__.py:86` | Update prompt, model, or active state of an agent. |
| `DELETE` | `/api/v1/admin/agent` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/agent/__init__.py:108` | Delete the agent and its associated storage. |
| `POST` | `/api/v1/admin/agent/chat` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/agent/builder.py:13` | Streaming chat with the Builder Agent (Vercel AI protocol). |
| `POST` | `/api/v1/admin/agent/preview/chat` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/agent/preview.py:18` | Preview chat endpoint for testing the agent in real time. |

## Admin API: Conversations & Takeover

| Method | Path | Auth | Status | Citation | Description |
|---|---|---|---|---|---|
| `GET` | `/api/v1/admin/agent/conversations` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/conversations.py:16` | List recent conversation threads for the agent. |
| `GET` | `/api/v1/admin/agent/conversations/{user_phone}/messages` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/conversations.py:25` | Retrieve full message transcript for a customer. |
| `GET` | `/api/v1/admin/agent/conversations/{user_phone}/status` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/conversations.py:36` | Check if an agent is currently paused for a user. |
| `POST` | `/api/v1/admin/agent/conversations/{user_phone}/pause` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/conversations.py:44` | Manually pause AI replies for a customer phone. |
| `POST` | `/api/v1/admin/agent/conversations/{user_phone}/resume` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/conversations.py:53` | Resume automated AI replies for a customer phone. |

## Admin API: Knowledge Base & RAG

| Method | Path | Auth | Status | Citation | Description |
|---|---|---|---|---|---|
| `GET` | `/api/v1/admin/knowledge` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/knowledge.py:66` | List knowledge bases associated with the agent. |
| `POST` | `/api/v1/admin/knowledge` | Supabase JWT + `X-Agent-Id` | `201` | `app/api/v1/admin/knowledge.py:71` | Create a new knowledge base. |
| `PATCH` | `/api/v1/admin/knowledge/{kb_id}` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/knowledge.py:79` | Update knowledge base name or description. |
| `DELETE` | `/api/v1/admin/knowledge/{kb_id}` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/knowledge.py:91` | Delete knowledge base and cascade delete chunks. |
| `POST` | `/api/v1/admin/knowledge/{kb_id}/sources/text` | Supabase JWT + `X-Agent-Id` | `202` | `app/api/v1/admin/knowledge.py:127` | Ingest raw text document into knowledge base. |
| `POST` | `/api/v1/admin/knowledge/{kb_id}/sources/url` | Supabase JWT + `X-Agent-Id` | `202` | `app/api/v1/admin/knowledge.py:142` | Scrape and ingest a web page into knowledge base. |
| `POST` | `/api/v1/admin/knowledge/{kb_id}/sources/file` | Supabase JWT + `X-Agent-Id` | `202` | `app/api/v1/admin/knowledge.py:178` | Upload document file (PDF, TXT, MD) for ingestion. |
| `POST` | `/api/v1/admin/knowledge/{kb_id}/sources/{source_uid}/reindex` | Supabase JWT + `X-Agent-Id` | `202` | `app/api/v1/admin/knowledge.py:158` | Trigger background re-indexing of a source. |
| `DELETE` | `/api/v1/admin/knowledge/{kb_id}/sources/{source_uid}` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/knowledge.py:116` | Remove source and delete associated vector chunks. |

## Admin API: MCP Servers, Scheduled Messages, Secrets & Workflows

| Method | Path | Auth | Status | Citation | Description |
|---|---|---|---|---|---|
| `GET` | `/api/v1/admin/agent/mcp-servers` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/mcp_servers.py:34` | List configured external MCP servers. |
| `POST` | `/api/v1/admin/agent/mcp-servers` | Supabase JWT + `X-Agent-Id` | `201` | `app/api/v1/admin/mcp_servers.py:39` | Add a new external MCP server. |
| `DELETE` | `/api/v1/admin/agent/mcp-servers/{server_id}` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/mcp_servers.py:68` | Remove an MCP server configuration. |
| `GET` | `/api/v1/admin/agent/scheduled` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/scheduled.py:72` | List scheduled messages for the agent. |
| `POST` | `/api/v1/admin/agent/scheduled` | Supabase JWT + `X-Agent-Id` | `201` | `app/api/v1/admin/scheduled.py:77` | Create a new scheduled message. |
| `DELETE` | `/api/v1/admin/agent/scheduled/{msg_id}` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/scheduled.py:98` | Delete a scheduled message. |
| `GET` | `/api/v1/admin/agent/secrets` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/secrets.py:16` | List names of configured tenant secrets. |
| `PUT` | `/api/v1/admin/agent/secrets/{name}` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/secrets.py:21` | Set or update a tenant secret value. |
| `DELETE` | `/api/v1/admin/agent/secrets/{name}` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/secrets.py:31` | Delete a tenant secret. |
| `GET` | `/api/v1/admin/agent/workflows` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/workflows.py:57` | List workflow definitions. |
| `POST` | `/api/v1/admin/agent/workflows` | Supabase JWT + `X-Agent-Id` | `201` | `app/api/v1/admin/workflows.py:68` | Create a new workflow definition. |
| `DELETE` | `/api/v1/admin/agent/workflows/{name}` | Supabase JWT + `X-Agent-Id` | `204` | `app/api/v1/admin/workflows.py:113` | Delete a workflow definition. |
| `GET` | `/api/v1/admin/agent/versions` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/versions.py:20` | List Git revision history for tenant tools. |
| `POST` | `/api/v1/admin/agent/versions/{commit_id}/rollback` | Supabase JWT + `X-Agent-Id` | `200` | `app/api/v1/admin/versions.py:39` | Roll back tenant tools to a previous commit. |
