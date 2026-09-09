-- Tables, constraints, and indexes for the agent platform (public schema).
-- Snapshot of the live Supabase database. See README.md.

-- ── Tables (dependency order) ────────────────────────────────────────────────

create table public.agents (
  id uuid default gen_random_uuid() not null,
  auth_user_id uuid,
  name text,
  system_prompt text default ''::text not null,
  model text,                                    -- null/empty = free platform model (gpt-oss)
  created_at timestamp with time zone default now(),
  updated_at timestamp with time zone default now(),
  is_active boolean default false not null
);

-- Per-(agent, channel) outbound routing handle (e.g. WhatsApp WABA client_id).
-- Populated opportunistically from inbound webhooks so scheduled fires can
-- resolve who-sends without binding the agent to any channel.
create table public.agent_channel_connections (
  agent_id uuid not null,
  channel text not null,
  account_ref text not null,
  updated_at timestamp with time zone default now() not null
);

create table public.agent_composio_auth (
  created_at timestamp with time zone default now() not null,
  updated_at timestamp with time zone default now() not null,
  auth_config_id text not null,
  name text,
  callback_url text,
  details jsonb,
  presets jsonb default '{}'::jsonb,
  id uuid default gen_random_uuid() not null,
  agent_id uuid
);

create table public.agent_events (
  id bigint generated always as identity not null,
  agent_id uuid not null,
  type text not null,
  payload jsonb default '{}'::jsonb not null,
  ts timestamp with time zone default now() not null
);

create table public.agent_knowledge_bases (
  id uuid default gen_random_uuid() not null,
  agent_id uuid not null,
  name text not null,
  description text,
  sources jsonb default '[]'::jsonb not null,
  is_active boolean default true not null,
  created_at timestamp with time zone default now(),
  updated_at timestamp with time zone default now()
);

create table public.agent_knowledge_chunks (
  id uuid default gen_random_uuid() not null,
  agent_id uuid not null,
  document_id uuid default gen_random_uuid() not null,
  document_name text not null,
  content text not null,
  embedding vector(3072),
  created_at timestamp with time zone default now(),
  kb_id uuid,
  source_uid uuid,
  source_url text
);

create table public.agent_mcp_servers (
  id uuid default gen_random_uuid() not null,
  agent_id uuid not null,
  name text not null,
  url text not null,
  auth_type text default 'none'::text not null,
  auth_header text,
  auth_secret text,
  extra_headers jsonb,
  created_at timestamp with time zone default now() not null,
  description text,
  is_active boolean default true not null
);

create table public.agent_messages (
  id uuid default gen_random_uuid() not null,
  agent_id uuid not null,
  user_phone text not null,
  role text not null,
  content text not null,
  created_at timestamp with time zone default now()
);

create table public.agent_pauses (
  agent_id uuid not null,
  user_phone text not null,
  paused_until timestamp with time zone not null
);

-- Per-conversation workflow checkpoint: which guided flow is active, the current
-- step, and a free-form data bag (collected inputs, computed values, flags). Lets
-- the agent resume a multi-step flow without re-deriving it from the transcript.
create table public.agent_workflow_state (
  agent_id uuid not null,
  user_phone text not null,
  workflow text not null,
  step text not null default '',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamp with time zone default now() not null
);

create table public.agent_scheduled_messages (
  id uuid default gen_random_uuid() not null,
  agent_id uuid not null,
  user_phone text not null,
  message text not null,
  trigger text not null,
  schedule text not null,
  next_run timestamp with time zone not null,
  created_at timestamp with time zone default now(),
  channel text default 'whatsapp'::text not null
);

create table public.agent_secrets (
  agent_id uuid not null,
  name text not null,
  value text not null
);

create table public.agent_usage_events (
  id bigint generated always as identity not null,
  agent_id uuid not null,
  channel text default 'whatsapp'::text not null,
  model text,
  input_tokens integer default 0 not null,
  output_tokens integer default 0 not null,
  cache_read_tokens integer default 0 not null,
  cache_write_tokens integer default 0 not null,
  total_tokens integer default 0 not null,
  requests integer default 0 not null,
  tool_calls integer default 0 not null,
  ts timestamp with time zone default now() not null,
  user_id text
);

create table public.user_api_keys (
  id uuid default gen_random_uuid() not null,
  auth_user_id uuid not null,
  name text not null,
  key_hash text not null,
  prefix text not null,
  created_at timestamp with time zone default now() not null,
  last_used_at timestamp with time zone
);

-- ── Primary keys ─────────────────────────────────────────────────────────────

alter table public.agents                  add constraint agents_pkey                primary key (id);
alter table public.agent_composio_auth     add constraint composio_auth_pkey         primary key (id);
alter table public.agent_events            add constraint agent_events_pkey          primary key (id);
alter table public.agent_knowledge_bases   add constraint knowledge_bases_pkey       primary key (id);
alter table public.agent_knowledge_chunks  add constraint knowledge_chunks_pkey      primary key (id);
alter table public.agent_mcp_servers       add constraint agent_mcp_servers_pkey     primary key (id);
alter table public.agent_messages          add constraint agent_messages_pkey        primary key (id);
alter table public.agent_pauses            add constraint conversation_pauses_pkey   primary key (agent_id, user_phone);
alter table public.agent_workflow_state    add constraint agent_workflow_state_pkey  primary key (agent_id, user_phone);
alter table public.agent_scheduled_messages add constraint scheduled_messages_pkey   primary key (id);
alter table public.agent_secrets           add constraint agent_secrets_pkey         primary key (agent_id, name);
alter table public.agent_usage_events      add constraint agent_usage_events_pkey    primary key (id);
alter table public.agent_channel_connections add constraint agent_channel_connections_pkey primary key (agent_id, channel);
alter table public.user_api_keys           add constraint user_api_keys_pkey         primary key (id);

-- ── Unique constraints ───────────────────────────────────────────────────────

alter table public.agent_mcp_servers add constraint agent_mcp_servers_agent_id_name_key unique (agent_id, name);
alter table public.user_api_keys     add constraint user_api_keys_key_hash_key          unique (key_hash);
alter table public.agent_channel_connections add constraint agent_channel_connections_channel_account_ref_key unique (channel, account_ref);

-- ── Check constraints ────────────────────────────────────────────────────────

alter table public.agent_mcp_servers add constraint agent_mcp_servers_auth_type_check
  check (auth_type = any (array['none'::text, 'bearer'::text, 'api_key'::text, 'header'::text]));
alter table public.agent_scheduled_messages add constraint scheduled_messages_trigger_check
  check (trigger = any (array['at'::text, 'cron'::text]));

-- ── Foreign keys ─────────────────────────────────────────────────────────────

alter table public.agent_composio_auth     add constraint composio_auth_agent_id_fkey      foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_events            add constraint agent_events_agent_id_fkey       foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_channel_connections add constraint agent_channel_connections_agent_id_fkey foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_knowledge_bases   add constraint knowledge_bases_agent_id_fkey    foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_knowledge_chunks  add constraint knowledge_chunks_agent_id_fkey   foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_knowledge_chunks  add constraint knowledge_chunks_kb_id_fkey      foreign key (kb_id) references public.agent_knowledge_bases(id) on delete cascade;
alter table public.agent_mcp_servers       add constraint agent_mcp_servers_agent_id_fkey  foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_messages          add constraint agent_messages_agent_id_fkey     foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_pauses            add constraint conversation_pauses_agent_id_fkey foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_workflow_state    add constraint agent_workflow_state_agent_id_fkey foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_scheduled_messages add constraint scheduled_messages_agent_id_fkey foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_secrets           add constraint agent_secrets_agent_id_fkey      foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.agent_usage_events      add constraint agent_usage_events_agent_id_fkey foreign key (agent_id) references public.agents(id) on delete cascade;
alter table public.user_api_keys           add constraint user_api_keys_auth_user_id_fkey  foreign key (auth_user_id) references auth.users(id) on delete cascade;

-- ── Secondary indexes ────────────────────────────────────────────────────────

create unique index composio_auth_agent_id_name_key on public.agent_composio_auth using btree (agent_id, name);
create index agent_events_agent_ts_idx        on public.agent_events using btree (agent_id, ts desc);
create index agent_knowledge_bases_agent_id   on public.agent_knowledge_bases using btree (agent_id);
create index agent_knowledge_chunks_agent_id  on public.agent_knowledge_chunks using btree (agent_id);
create index agent_usage_events_agent_ts_idx  on public.agent_usage_events using btree (agent_id, ts desc);
create index user_api_keys_user_idx           on public.user_api_keys using btree (auth_user_id);
