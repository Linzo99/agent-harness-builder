-- RPC functions for the agent platform (public schema), called via PostgREST
-- db.rpc(...). Definitions as returned by pg_get_functiondef.

-- Knowledge search: cosine similarity over active sources for an agent.
create or replace function public.match_knowledge(
  query_embedding vector,
  match_agent_id uuid,
  match_count integer default 5,
  match_threshold double precision default 0.5
)
returns table(id uuid, kb_id uuid, source_uid uuid, document_name text, content text, similarity double precision)
language sql
stable
as $function$
  SELECT
    kc.id,
    kc.kb_id,
    kc.source_uid,
    kc.document_name,
    kc.content,
    1 - (kc.embedding <=> query_embedding) AS similarity
  FROM agent_knowledge_chunks kc
  JOIN agent_knowledge_bases  kb ON kb.id = kc.kb_id
  WHERE kc.agent_id  = match_agent_id
    AND kb.is_active = TRUE
    AND EXISTS (
        SELECT 1
        FROM jsonb_array_elements(kb.sources) AS src
        WHERE (src->>'uid')    = kc.source_uid::text
          AND (src->>'active') = 'true'
    )
    AND 1 - (kc.embedding <=> query_embedding) > match_threshold
  ORDER BY kc.embedding <=> query_embedding
  LIMIT match_count;
$function$;

-- Conversation list with last-message preview and pause state.
create or replace function public.list_conversations(
  _agent_id uuid,
  _limit integer default 50,
  _offset integer default 0
)
returns table(agent_id uuid, user_phone text, last_message_at timestamp with time zone, message_count bigint, last_message text, is_paused boolean)
language sql
stable
as $function$
  select
    c.agent_id,
    c.user_phone,
    c.last_message_at,
    c.message_count,
    (select m.content
       from public.agent_messages m
      where m.agent_id = c.agent_id and m.user_phone = c.user_phone
      order by m.created_at desc
      limit 1) as last_message,
    exists (
      select 1 from public.agent_pauses p
       where p.agent_id = c.agent_id
         and p.user_phone = c.user_phone
         and p.paused_until > now()
    ) as is_paused
  from public.agent_conversations c
  where c.agent_id = _agent_id
  order by c.last_message_at desc nulls last
  limit _limit offset _offset
$function$;

-- Usage metering: all-time totals + zero-filled daily series, in one call.
create or replace function public.agent_usage_summary(_agent_id uuid, _days integer default 30)
returns jsonb
language sql
stable
as $function$
  with totals as (
    select
      coalesce(sum(input_tokens), 0)       as input_tokens,
      coalesce(sum(output_tokens), 0)      as output_tokens,
      coalesce(sum(cache_read_tokens), 0)  as cache_read_tokens,
      coalesce(sum(cache_write_tokens), 0) as cache_write_tokens,
      coalesce(sum(total_tokens), 0)       as total_tokens,
      coalesce(sum(requests), 0)           as requests,
      coalesce(sum(tool_calls), 0)         as tool_calls,
      count(*)                             as runs
    from public.agent_usage_events
    where agent_id = _agent_id
  ),
  daily as (
    select gs.d::date as day,
           count(u.id) as runs,
           coalesce(sum(u.total_tokens), 0) as tokens
    from generate_series(
           current_date - (_days - 1),
           current_date,
           interval '1 day'
         ) as gs(d)
    left join public.agent_usage_events u
      on u.agent_id = _agent_id
     and u.ts >= gs.d
     and u.ts <  gs.d + interval '1 day'
    group by gs.d
    order by gs.d
  )
  select jsonb_build_object(
    'totals', (select to_jsonb(t) from totals t),
    'daily',  coalesce(
                (select jsonb_agg(
                          jsonb_build_object('day', d.day, 'runs', d.runs, 'tokens', d.tokens)
                          order by d.day)
                 from daily d),
                '[]'::jsonb)
  );
$function$;

-- ── Recurring scheduled messages (owner dashboard → native pg_cron) ──────────
-- SECURITY DEFINER so the backend (service_role) can manage cron.job. Callable
-- only with the service-role key (execute revoked from anon/authenticated).

create or replace function public.agent_schedule_cron(
  p_id uuid, p_agent_id uuid, p_user_phone text, p_message text, p_channel text, p_cron text
) returns void
language plpgsql security definer set search_path = public, cron, vault
as $function$
begin
  perform cron.schedule(
    'agent-sched-' || p_id::text,
    p_cron,
    format($cmd$
      select net.http_post(
        url     := (select decrypted_secret from vault.decrypted_secrets where name = 'scheduler_url'),
        headers := jsonb_build_object(
                     'X-Scheduler-Secret', (select decrypted_secret from vault.decrypted_secrets where name = 'scheduler_secret'),
                     'Content-Type', 'application/json'),
        body    := jsonb_build_array(jsonb_build_object(
                     'agent_id', %L, 'user_phone', %L, 'message', %L, 'channel', %L))
      );
    $cmd$, p_agent_id, p_user_phone, p_message, p_channel)
  );
end;
$function$;

create or replace function public.agent_unschedule_cron(p_id uuid)
returns void
language plpgsql security definer set search_path = public, cron
as $function$
begin
  if exists (select 1 from cron.job where jobname = 'agent-sched-' || p_id::text) then
    perform cron.unschedule('agent-sched-' || p_id::text);
  end if;
end;
$function$;

revoke all on function public.agent_schedule_cron(uuid, uuid, text, text, text, text) from public, anon, authenticated;
revoke all on function public.agent_unschedule_cron(uuid) from public, anon, authenticated;
grant execute on function public.agent_schedule_cron(uuid, uuid, text, text, text, text) to service_role;
grant execute on function public.agent_unschedule_cron(uuid) to service_role;
