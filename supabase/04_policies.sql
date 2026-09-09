-- Row-level security for the agent platform (public schema).
--
-- All tables have RLS enabled. The backend connects with the service-role key,
-- which bypasses RLS; these policies scope what the browser (authenticated)
-- client may read/write. The common rule: a user may touch rows for agents they
-- own (agents.auth_user_id = auth.uid()). Tables with only a SELECT policy are
-- written exclusively by the service role.

alter table public.agents                   enable row level security;
alter table public.agent_composio_auth      enable row level security;
alter table public.agent_events             enable row level security;
alter table public.agent_knowledge_bases    enable row level security;
alter table public.agent_knowledge_chunks   enable row level security;
alter table public.agent_mcp_servers        enable row level security;
alter table public.agent_messages           enable row level security;
alter table public.agent_pauses             enable row level security;
alter table public.agent_scheduled_messages enable row level security;
alter table public.agent_secrets            enable row level security;
alter table public.agent_usage_events       enable row level security;
alter table public.agent_channel_connections enable row level security;  -- service-role only, no policy
alter table public.agent_workflow_state     enable row level security;  -- service-role only, no policy
alter table public.user_api_keys            enable row level security;

-- ── agents — owner-scoped, no DELETE policy ──────────────────────────────────
create policy "agents_insert_own" on public.agents
  for insert with check (auth_user_id = auth.uid());
create policy "agents_select_own" on public.agents
  for select to authenticated using (auth_user_id = auth.uid());
create policy "agents_update_own" on public.agents
  for update to authenticated using (auth_user_id = auth.uid()) with check (auth_user_id = auth.uid());

-- ── Full owner access (ALL) on the agent's child tables ──────────────────────
create policy "composio_auth_own" on public.agent_composio_auth
  for all
  using     (exists (select 1 from public.agents where agents.id = agent_composio_auth.agent_id and agents.auth_user_id = auth.uid()))
  with check (exists (select 1 from public.agents where agents.id = agent_composio_auth.agent_id and agents.auth_user_id = auth.uid()));

create policy "agent_knowledge_bases_own" on public.agent_knowledge_bases
  for all to authenticated
  using     (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()))
  with check (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()));

create policy "agent_knowledge_chunks_own" on public.agent_knowledge_chunks
  for all to authenticated
  using     (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()))
  with check (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()));

create policy "agent_mcp_servers: owner access" on public.agent_mcp_servers
  for all
  using (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()));

create policy "agent_pauses_own" on public.agent_pauses
  for all to authenticated
  using     (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()))
  with check (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()));

create policy "scheduled_messages_own" on public.agent_scheduled_messages
  for all to authenticated
  using     (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()))
  with check (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()));

create policy "agent_secrets_own" on public.agent_secrets
  for all to authenticated
  using     (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()))
  with check (agent_id in (select agents.id from public.agents where agents.auth_user_id = auth.uid()));

create policy "user_api_keys_own" on public.user_api_keys
  for all to authenticated
  using (auth_user_id = (select auth.uid()));

-- ── Read-only owner access (SELECT) — these tables are written by the service role ──
create policy "Owners can read their agent events" on public.agent_events
  for select using (agent_id in (select agents.id from public.agents where agents.auth_user_id = (select auth.uid())));

create policy "agent_messages_select_own" on public.agent_messages
  for select using (agent_id in (select agents.id from public.agents where agents.auth_user_id = (select auth.uid())));

create policy "Owners can read their agent usage" on public.agent_usage_events
  for select using (agent_id in (select agents.id from public.agents where agents.auth_user_id = (select auth.uid())));
