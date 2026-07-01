# Scheduling

Scheduled messages are fired by **Supabase**, not an in-process loop. Supabase
owns the schedule and the backend is a pure executor — it never polls or mutates
`agent_scheduled_messages` on the firing path.

## Architecture

```
Wasm tool (schedule_once*) ─▶ host_schedule ─▶ Scheduler.schedule_message()
                                                      └─ inserts a one-off row (trigger='at')

Supabase pg_cron ── every minute ──▶ sweep due one-offs:
    DELETE … WHERE trigger='at' AND next_run<=now() RETURNING *
        └─ net.http_post(batch)  ─▶  POST /api/v1/scheduler/run
                                          └─ Scheduler.fire_job() per job → runs the agent → channel send
```

- **One-offs** (`trigger='at'`): rows in `agent_scheduled_messages`. Supabase sweeps them
  with `DELETE … RETURNING` and POSTs the batch as a JSON array. The row is gone the
  moment it's dispatched → **at-most-once** (a failed POST/agent run is *not* retried;
  no lease).
- **Recurring**: a row (`trigger='cron'`, `schedule=<cron expr>`) **plus** a native
  `pg_cron` job (`agent-sched-<row id>`) that POSTs the job at its cron time. Created by
  the **owner dashboard** via the `agent_schedule_cron` RPC (SECURITY DEFINER,
  service-role only) and removed via `agent_unschedule_cron`. Wasm tools can **not**
  create recurring schedules — they only get one-offs (`schedule_once`/`schedule_once_to`);
  the host rejects `cron` and the SDK no longer exposes `schedule_cron*`.
- **Backend** = pure executor. `POST /api/v1/scheduler/run` takes a batch of jobs in the
  body (`[{agent_id, user_phone, message, channel}]`), auths via the `X-Scheduler-Secret`
  header, and fires them all concurrently (`asyncio.gather` — the agent handles
  concurrency). It never reads or writes the table.

Code: `app/services/cron/scheduler.py` (`Scheduler` class), `app/api/v1/scheduler.py`
(endpoint), `app/services/wasm/host_schedule.py` (one-off creation from tools).

## Supabase setup (already provisioned)

`pg_cron` + `pg_net` are installed. Secret + URL live in **Vault** so the cron body
holds no plaintext and the URL is updated in one place:

- `vault.secrets` → `scheduler_secret` (must match backend `SCHEDULER_SECRET`)
- `vault.secrets` → `scheduler_url` (the public `…/api/v1/scheduler/run` URL)

The sweep job (`cron.job` name `fire-oneoff-messages`, jobid 5):

```sql
select cron.schedule('fire-oneoff-messages', '* * * * *', $job$
  with sent as (
    delete from public.agent_scheduled_messages
     where trigger = 'at'
       and next_run <= now()
       and (select decrypted_secret from vault.decrypted_secrets where name='scheduler_url') ~ '^https?://'
    returning *
  )
  select net.http_post(
    url     := (select decrypted_secret from vault.decrypted_secrets where name='scheduler_url'),
    headers := jsonb_build_object(
                 'X-Scheduler-Secret', (select decrypted_secret from vault.decrypted_secrets where name='scheduler_secret'),
                 'Content-Type', 'application/json'),
    body    := jsonb_agg(to_jsonb(sent.*))
  ) from sent having count(*) > 0;
$job$);
```

The `~ '^https?://'` gate makes the job a **safe no-op** while `scheduler_url` is a
placeholder — it deletes nothing and posts nothing until a real URL is set.

> **Status: the cron is currently DISABLED** (`active = false`), and `scheduler_url`
> is the placeholder `PLACEHOLDER_SET_PUBLIC_URL`.

## Enabling it (prod)

1. Backend `.env`: set `SCHEDULER_SECRET` to the value stored in `vault.secrets.scheduler_secret` (restart). The endpoint 503s until this is set.
2. Point the URL at the public backend (Supabase is cloud — it cannot reach `localhost`; use a deployed URL or a tunnel like ngrok):
   ```sql
   select vault.update_secret(
     (select id from vault.secrets where name='scheduler_url'),
     'https://your-public-backend/api/v1/scheduler/run'
   );
   ```
3. Enable the sweep:
   ```sql
   select cron.alter_job((select jobid from cron.job where jobname='fire-oneoff-messages'), active := true);
   ```

## Recurring broadcasts

Created from the **owner dashboard** (Scheduled → Recurring). The backend inserts a
`trigger='cron'` row and calls the `agent_schedule_cron` RPC, which registers a native
pg_cron job named `agent-sched-<row id>` (one per schedule). Cancelling deletes the row
and calls `agent_unschedule_cron`. Both RPCs are SECURITY DEFINER, service-role only —
see `supabase/03_functions.sql`. A recurring job's cron command is the same
`net.http_post(...)` shape as the sweep, with a single hard-coded job payload.

## Operations

```sql
-- recent runs
select * from cron.job_run_details where jobid = 5 order by start_time desc limit 10;
-- disable / enable
select cron.alter_job(5, active := false);
select cron.alter_job(5, active := true);
-- rotate the secret (also update backend .env to match)
select vault.update_secret((select id from vault.secrets where name='scheduler_secret'), '<new-secret>');
```

## Notes

- **At-most-once.** Dropping the lease + the DB roundtrip means a failed fire is lost,
  not retried. Acceptable for reminders; if a job must never be missed, add a lease
  (`locked_until`) and have the backend finish by id.
- Timing granularity = the cron cadence (1 min). Use `'30 seconds'` for tighter one-offs.
- A whole sweep is **one** POST carrying all due jobs; the endpoint fans out internally.
