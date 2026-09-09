# Database Schema Reference

> For database administrators, backend developers, and data architects.

This reference documents the relational database schema implemented in PostgreSQL / Supabase (`public` schema), including tables, constraints, foreign keys, and indexes.

## Entity Overview

| Table | Primary Key | Citation | Purpose |
|---|---|---|---|
| `agents` | `id` (UUID) | `supabase/01_tables.sql:6-15, 158` | Agent tenant configurations, system prompts, and assigned model. |
| `agent_channel_connections` | `(agent_id, channel)` | `supabase/01_tables.sql:20-25, 170` | Outbound channel routing handles (e.g. WABA client ID). |
| `agent_composio_auth` | `id` (UUID) | `supabase/01_tables.sql:27-37, 159` | Composio integration configurations and connection metadata. |
| `agent_events` | `id` (BIGINT) | `supabase/01_tables.sql:39-46, 160` | Operational audit events and logs per agent. |
| `agent_knowledge_bases` | `id` (UUID) | `supabase/01_tables.sql:47-56, 161` | Knowledge base containers and active state. |
| `agent_knowledge_chunks` | `id` (UUID) | `supabase/01_tables.sql:58-69, 162` | Text chunks and 3072-dimensional pgvector embeddings. |
| `agent_mcp_servers` | `id` (UUID) | `supabase/01_tables.sql:71-83, 163` | External Model Context Protocol server endpoints and auth. |
| `agent_messages` | `id` (UUID) | `supabase/01_tables.sql:85-92, 164` | Transcripts of conversation turns across channels. |
| `agent_pauses` | `(agent_id, user_phone)` | `supabase/01_tables.sql:94-98, 165` | Active conversation pause expirations for human takeover. |
| `agent_workflow_state` | `(agent_id, user_phone)` | `supabase/01_tables.sql:103-110, 166` | Active multi-step workflow checkpoints and collected data. |
| `agent_scheduled_messages` | `id` (UUID) | `supabase/01_tables.sql:112-122, 167` | One-off reminders and recurring broadcast schedules. |
| `agent_secrets` | `(agent_id, name)` | `supabase/01_tables.sql:124-128, 168` | Encrypted or plaintext per-tenant secrets for tools. |
| `agent_usage_events` | `id` (BIGINT) | `supabase/01_tables.sql:130-144, 169` | Token usage, request counts, and tool invocations per turn. |
| `user_api_keys` | `id` (UUID) | `supabase/01_tables.sql:146-154, 171` | API keys for administrative API access. |

## Table Specifications

### `agents`
| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `uuid` | No | `gen_random_uuid()` | Unique agent identifier. |
| `auth_user_id` | `uuid` | Yes | `NULL` | Supabase auth user owning the agent. |
| `name` | `text` | Yes | `NULL` | Business or agent display name. |
| `system_prompt` | `text` | No | `''` | Base prompt guiding agent responses. |
| `model` | `text` | Yes | `NULL` | Assigned LLM model identifier. |
| `is_active` | `boolean` | No | `false` | Active status of the agent. |
| `created_at` | `timestamptz` | Yes | `now()` | Creation timestamp. |
| `updated_at` | `timestamptz` | Yes | `now()` | Last modification timestamp. |

### `agent_knowledge_chunks`
| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `uuid` | No | `gen_random_uuid()` | Unique chunk identifier. |
| `agent_id` | `uuid` | No | `NULL` | FK → `agents.id` ON DELETE CASCADE (`supabase/01_tables.sql:192`). |
| `kb_id` | `uuid` | Yes | `NULL` | FK → `agent_knowledge_bases.id` ON DELETE CASCADE (`supabase/01_tables.sql:193`). |
| `document_id` | `uuid` | No | `gen_random_uuid()` | Source document grouping identifier. |
| `document_name` | `text` | No | `NULL` | Original filename or document title. |
| `content` | `text` | No | `NULL` | Chunk text content. |
| `embedding` | `vector(3072)` | Yes | `NULL` | Dense vector embedding for semantic search. |
| `source_uid` | `uuid` | Yes | `NULL` | Unique source record identifier. |
| `source_url` | `text` | Yes | `NULL` | Web URL if source was ingested from the web. |
| `created_at` | `timestamptz` | Yes | `now()` | Creation timestamp. |

### `agent_scheduled_messages`
| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | `uuid` | No | `gen_random_uuid()` | Unique scheduled job identifier. |
| `agent_id` | `uuid` | No | `NULL` | FK → `agents.id` ON DELETE CASCADE (`supabase/01_tables.sql:198`). |
| `user_phone` | `text` | No | `NULL` | Target recipient phone or identifier. |
| `message` | `text` | No | `NULL` | Prompt or message content to deliver. |
| `trigger` | `text` | No | `NULL` | CHECK `trigger IN ('at', 'cron')` (`supabase/01_tables.sql:183-184`). |
| `schedule` | `text` | No | `NULL` | Cron expression or scheduled timestamp. |
| `next_run` | `timestamptz` | No | `NULL` | Next scheduled execution timestamp. |
| `channel` | `text` | No | `'whatsapp'` | Channel identifier for message delivery. |
| `created_at` | `timestamptz` | Yes | `now()` | Creation timestamp. |

## Secondary Indexes

| Index Name | Table | Columns | Citation |
|---|---|---|---|
| `composio_auth_agent_id_name_key` | `agent_composio_auth` | `(agent_id, name)` UNIQUE | `supabase/01_tables.sql:205` |
| `agent_events_agent_ts_idx` | `agent_events` | `(agent_id, ts DESC)` | `supabase/01_tables.sql:206` |
| `agent_knowledge_bases_agent_id` | `agent_knowledge_bases` | `(agent_id)` | `supabase/01_tables.sql:207` |
| `agent_knowledge_chunks_agent_id` | `agent_knowledge_chunks` | `(agent_id)` | `supabase/01_tables.sql:208` |
| `agent_usage_events_agent_ts_idx` | `agent_usage_events` | `(agent_id, ts DESC)` | `supabase/01_tables.sql:209` |
| `user_api_keys_user_idx` | `user_api_keys` | `(auth_user_id)` | `supabase/01_tables.sql:210` |
