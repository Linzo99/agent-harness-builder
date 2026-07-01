# Supabase state

A snapshot of this platform's Supabase objects (public schema), captured
2026-06-13. The backend manages the database via the service-role key; there is
no migration framework, so this folder is the source-of-truth record of the live
schema. It's a **manual snapshot** — when you change the DB, update these files
(or re-dump from the catalog).

## Files (apply in order)

| File | Contents |
|------|----------|
| `01_tables.sql` | Tables, primary/unique/check/foreign-key constraints, secondary indexes |
| `02_views.sql`  | Views (`agent_conversations`) |
| `03_functions.sql` | RPC functions: `match_knowledge`, `list_conversations`, `agent_usage_summary` |
| `04_policies.sql` | RLS enablement + policies |
| `05_cron.sql`   | pg_cron jobs (`purge-agent-events`, `fire-oneoff-messages`) |

## Required extensions

- `vector` — knowledge embeddings (`agent_knowledge_chunks.embedding`)
- `pg_cron` + `pg_net` — scheduled-message firing (see `../SCHEDULING.md`)
- `supabase_vault` — stores the scheduler secret + URL

## Vault secrets (values not stored here)

- `scheduler_secret` — shared secret for `POST /api/v1/scheduler/run`; must match the backend `SCHEDULER_SECRET`.
- `scheduler_url` — public backend URL for the scheduler sweep (currently a placeholder).

## Auth / ownership model

Every table has RLS enabled. The backend (service-role key) bypasses RLS; the
browser (`authenticated`) client is scoped by the policies in `04_policies.sql` —
the rule throughout is "rows for agents you own" (`agents.auth_user_id = auth.uid()`).
Tables written only by the backend (`agent_events`, `agent_messages`,
`agent_usage_events`) expose just a SELECT policy to owners.

## Scope note

This Supabase project is **shared with another application (DriveWise)**. Its
objects are intentionally **not** captured here: tables `tenants`, `clients`,
`messages`, `extra_waba_charges`, and the cron job `report-extra-wabas-monthly`.
Only the agent platform's own objects (`agents`, `agent_*`, `user_api_keys`) are
recorded.
