"""Reserved scheduler endpoint — driven by Supabase, not a user session.

Supabase owns the schedule: pg_cron sweeps due one-offs (DELETE … RETURNING) and
runs recurring jobs as native pg_cron entries, then POSTs the due jobs here as a
single batch via pg_net. This endpoint is a pure executor — it runs the agent for
each job and never touches the agent_scheduled_messages table. Authenticated with a
shared secret in the X-Scheduler-Secret header.
"""
from __future__ import annotations

import asyncio
import hmac

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict

from app.config import settings
from app.services.cron.scheduler import Scheduler

router = APIRouter(prefix="/api/v1/scheduler", tags=["scheduler"])


class ScheduledJob(BaseModel):
    # Supabase sends whole rows (to_jsonb) for one-offs; ignore extra columns.
    model_config = ConfigDict(extra="ignore")
    agent_id: str
    user_phone: str
    message: str
    channel: str = "whatsapp"


@router.post("/run")
async def run(jobs: list[ScheduledJob], x_scheduler_secret: str = Header(default="")) -> dict:
    if not settings.scheduler_secret:
        raise HTTPException(status_code=503, detail="scheduler endpoint not configured")
    if not hmac.compare_digest(x_scheduler_secret, settings.scheduler_secret):
        raise HTTPException(status_code=401, detail="invalid scheduler secret")

    # The agent is built to handle many concurrent conversations — fire all at once.
    # fire_job swallows its own errors, so one bad job won't sink the batch.
    await asyncio.gather(*(Scheduler.fire_job(j.agent_id, j.user_phone, j.message, j.channel) for j in jobs))
    return {"fired": len(jobs)}
