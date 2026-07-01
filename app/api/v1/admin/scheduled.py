from __future__ import annotations

from datetime import datetime, timezone

from croniter import croniter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.api.v1.deps import get_current_agent
from app.services.database import ScheduledMessageService


router = APIRouter()

class ScheduleCreate(BaseModel):
    user_phone: str = Field(..., min_length=1, description="Recipient phone (E.164)")
    message: str = Field(..., min_length=1)
    channel: str = "whatsapp"
    run_at: datetime | None = None   # one-off (client sends UTC ISO)
    cron: str | None = None          # recurring (UTC cron expression)

    @model_validator(mode="after")
    def _exactly_one(self) -> "ScheduleCreate":
        if bool(self.run_at) == bool(self.cron):
            raise ValueError("provide exactly one of run_at or cron")
        return self


async def _delete(agent_id: str, msg_id: str) -> bool:
    """Cancel a scheduled message (and its pg_cron job, if recurring)."""
    deleted = await ScheduledMessageService.delete_for_agent(agent_id, msg_id)
    if not deleted:
        return False
    if deleted[0].get("trigger") == "cron":
        await ScheduledMessageService.unschedule_cron_job(msg_id)
    return True


async def _create(agent_id: str, body: ScheduleCreate) -> str:
    """Insert a scheduled message (and its pg_cron job, if recurring). Returns the id."""
    phone = body.user_phone.strip()

    if body.cron:
        if not croniter.is_valid(body.cron):
            raise HTTPException(status_code=400, detail="invalid cron expression")
        next_run = croniter(body.cron, datetime.now(timezone.utc)).get_next(datetime).isoformat()
        msg_id = await ScheduledMessageService.insert(
            agent_id=agent_id, user_phone=phone, message=body.message,
            trigger="cron", schedule=body.cron, next_run=next_run, channel=body.channel,
        )
        try:
            await ScheduledMessageService.schedule_cron_job(
                msg_id=msg_id, agent_id=agent_id, user_phone=phone,
                message=body.message, channel=body.channel, cron=body.cron,
            )
        except Exception:
            await ScheduledMessageService.delete_for_agent(agent_id, msg_id)
            raise HTTPException(status_code=502, detail="failed to register recurring schedule")
        return msg_id

    run_at = body.run_at if body.run_at.tzinfo else body.run_at.replace(tzinfo=timezone.utc)
    if run_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="run_at must be in the future")
    iso = run_at.isoformat()
    return await ScheduledMessageService.insert(
        agent_id=agent_id, user_phone=phone, message=body.message,
        trigger="at", schedule=iso, next_run=iso, channel=body.channel,
    )



@router.get("/agent/scheduled")
async def list_scheduled(current: dict = Depends(get_current_agent)) -> list:
    return await ScheduledMessageService.list_for_agent(current["id"])


@router.post("/agent/scheduled", status_code=201)
async def create_scheduled(
    body: ScheduleCreate,
    current: dict = Depends(get_current_agent),
) -> dict:
    return {"id": await _create(current["id"], body)}


@router.put("/agent/scheduled/{msg_id}")
async def update_scheduled(
    msg_id: str,
    body: ScheduleCreate,
    current: dict = Depends(get_current_agent),
) -> dict:
    # Edit = cancel the old schedule, then create the new one (handles the
    # pg_cron job on both sides). A new id is returned.
    if not await _delete(current["id"], msg_id):
        raise HTTPException(status_code=404, detail="scheduled message not found")
    return {"id": await _create(current["id"], body)}


@router.delete("/agent/scheduled/{msg_id}", status_code=204)
async def delete_scheduled(
    msg_id: str,
    current: dict = Depends(get_current_agent),
) -> None:
    if not await _delete(current["id"], msg_id):
        raise HTTPException(status_code=404, detail="scheduled message not found")
