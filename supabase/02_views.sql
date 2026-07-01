-- Views for the agent platform (public schema).

-- Per-(agent, user) conversation rollup, used by list_conversations().
create or replace view public.agent_conversations as
  select
    agent_id,
    user_phone,
    max(created_at) as last_message_at,
    count(*)        as message_count
  from public.agent_messages
  group by agent_id, user_phone;
