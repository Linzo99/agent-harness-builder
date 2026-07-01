-- Scheduled jobs (pg_cron) owned by the agent platform.
-- Requires extensions: pg_cron, pg_net, supabase_vault (see README.md).
-- Firing model is documented in ../SCHEDULING.md.

-- Daily purge of the diagnostic event log (entries older than 30 days).
select cron.schedule(
  'purge-agent-events',
  '0 4 * * *',
  $job$ delete from public.agent_events where ts < now() - interval '30 days' $job$
);

-- One-off scheduled-message sweep: delete due 'at' rows and POST the batch to
-- the backend executor. URL + secret come from Vault (names below). The
-- `~ '^https?://'` guard makes it a no-op until a real URL is set.
--
-- NOTE: created DISABLED (active := false). Enable in prod after setting the
-- Vault scheduler_url and the backend SCHEDULER_SECRET — see ../SCHEDULING.md.
select cron.schedule(
  'fire-oneoff-messages',
  '* * * * *',
  $job$
  with sent as (
    delete from public.agent_scheduled_messages
     where trigger = 'at'
       and next_run <= now()
       and (select decrypted_secret from vault.decrypted_secrets where name = 'scheduler_url') ~ '^https?://'
    returning *
  )
  select net.http_post(
    url     := (select decrypted_secret from vault.decrypted_secrets where name = 'scheduler_url'),
    headers := jsonb_build_object(
                 'X-Scheduler-Secret', (select decrypted_secret from vault.decrypted_secrets where name = 'scheduler_secret'),
                 'Content-Type', 'application/json'),
    body    := jsonb_agg(to_jsonb(sent.*))
  ) from sent having count(*) > 0;
  $job$
);
select cron.alter_job((select jobid from cron.job where jobname = 'fire-oneoff-messages'), active := false);

-- Recurring broadcasts are admin-created, one native pg_cron job each, e.g.:
--   select cron.schedule('sched-<name>', '0 9 * * 1', $job$
--     select net.http_post(
--       url     := (select decrypted_secret from vault.decrypted_secrets where name='scheduler_url'),
--       headers := jsonb_build_object('X-Scheduler-Secret',(select decrypted_secret from vault.decrypted_secrets where name='scheduler_secret'),'Content-Type','application/json'),
--       body    := jsonb_build_array(jsonb_build_object('agent_id','…','user_phone','…','message','…','channel','whatsapp'))
--     );
--   $job$);
-- Delete with: select cron.unschedule('sched-<name>');
