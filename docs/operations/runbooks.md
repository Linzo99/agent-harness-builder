# Operational Runbooks

> For on-call engineers and operators responding to platform alerts and incidents.

This document provides symptom, diagnosis, and remediation procedures for common operational failure modes.

## Runbook Index

- [RB-01: Sandboxed Tool Timeout or Failure](#rb-01-sandboxed-tool-timeout-or-failure)
- [RB-02: Scheduler Firing Failure or 503 Unavailable](#rb-02-scheduler-firing-failure-or-503-unavailable)
- [RB-03: Webhook 401 Unauthorized Rejections](#rb-03-webhook-401-unauthorized-rejections)
- [RB-04: Agent Cache Inconsistency](#rb-04-agent-cache-inconsistency)

---

### RB-01: Sandboxed Tool Timeout or Failure

#### Symptom
Agent responses fail with "Tool execution timed out" or tool invocations hang for 30 seconds (`app/config.py:50`).

#### Diagnosis
1. Inspect application logs for `wasm_exec_timeout` or Wasm runtime panics (`app/services/wasm/host.py:146`).
2. Check if the tool attempted an outbound HTTP request that exceeded the 15-second host HTTP limit (`app/config.py:51`).
3. Verify SQLite queries inside `/workspace/*.db` for unindexed scans or database lock contention.

#### Remediation
1. If the tool binary has a bug or infinite loop, fix the Rust source under `volumes/<agent_id>/tool/src/main.rs`.
2. Recompile the tool module:
   ```bash
   ./scripts/build_customer_tool.sh <agent_id>
   ```
3. The platform will automatically reload the new module on the next execution turn (`app/services/wasm/host.py:16-17`).

---

### RB-02: Scheduler Firing Failure or 503 Unavailable

#### Symptom
Scheduled one-off messages or recurring broadcasts are not delivered to customers.

#### Diagnosis
1. Check if `POST /api/v1/scheduler/run` returns `503 Service Unavailable` (`app/api/v1/scheduler.py:27`). This indicates `SCHEDULER_SECRET` is unset in `.env` (`app/config.py:42`).
2. Check Supabase pg_cron execution history in the database (`SCHEDULING.md:100`):
   ```sql
   SELECT * FROM cron.job_run_details ORDER BY start_time DESC LIMIT 10;
   ```
3. Check whether the cron job `fire-oneoff-messages` is enabled (`active = true`, `SCHEDULING.md:69-70`).

#### Remediation
1. Set `SCHEDULER_SECRET` in `.env` and restart the backend server.
2. In Supabase SQL Editor, update the public URL and secret in Vault (`SCHEDULING.md:77-80`):
   ```sql
   SELECT vault.update_secret(
     (SELECT id FROM vault.secrets WHERE name='scheduler_url'),
     'https://<your-public-backend>/api/v1/scheduler/run'
   );
   ```
3. Activate the sweep cron job:
   ```sql
   SELECT cron.alter_job((SELECT jobid FROM cron.job WHERE jobname='fire-oneoff-messages'), active := true);
   ```

---

### RB-03: Webhook 401 Unauthorized Rejections

#### Symptom
Messaging platforms report webhook delivery failures with `401 Unauthorized` (`app/api/v1/channels.py:30`).

#### Diagnosis
1. Check the logs for `verify_signature` rejections (`app/services/channels/base.py:51-62`).
2. Confirm whether the incoming webhook payload header matches the agent's configured webhook secret.

#### Remediation
1. Verify or update the webhook secret for the agent via the admin API (`app/api/v1/admin/agent/whatsapp.py:332`):
   ```bash
   curl -X POST "http://localhost:8000/api/v1/admin/agent/whatsapp/webhook-secret" \
     -H "Authorization: Bearer <SUPABASE_JWT>" \
     -H "X-Agent-Id: <AGENT_ID>" \
     -H "Content-Type: application/json" \
     -d '{"secret": "<new_secret>"}'
   ```

---

### RB-04: Agent Cache Inconsistency

#### Symptom
Agent continues using an outdated system prompt or stale secret configuration after updates.

#### Diagnosis
1. In-memory configuration is cached for `settings.agent_cache_ttl` (default: 30 seconds, `app/config.py:63`).

#### Remediation
1. Wait 30 seconds for automatic cache expiration, or trigger explicit eviction programmatically via `AgentContext.invalidate_cache(agent_id)` (`app/context.py:57-59`).
