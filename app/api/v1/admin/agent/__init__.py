import asyncio
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.v1.deps import get_auth_user, get_current_agent
from app.config import settings
from app.context import AgentContext
from app.services.agent.model import CATALOG, MODEL_API_KEY
from app.services.database import AgentService, ScheduledMessageService
from app.utils.agent.build import ensure_crate
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()

# Keep strong refs to background volume-init tasks so they aren't GC'd mid-run.
_init_tasks: set[asyncio.Task] = set()


def _serialize(row: dict, *, has_model_key: bool = False) -> dict:
    from app.config import settings
    return {
        "id":            row["id"],
        "auth_user_id":  row["auth_user_id"],
        "name":          row["name"],
        "system_prompt": row["system_prompt"],
        "is_active":     row["is_active"],
        "model":         row.get("model") or "",
        "has_model_key": has_model_key,
        "webhook_base": (
            f"{settings.public_base_url.rstrip('/')}/api/v1/webhook/{row['id']}"
        ),
        "channel_webhook": (
            f"{settings.public_base_url.rstrip('/')}/api/v1/channels/whatsapp/{row['id']}"
        ),
    }

async def _init_volume(agent_id: str) -> None:
    try:
        await ensure_crate(agent_id)
    except Exception as exc:
        logger.warning("agent_volume_init_failed", agent_id=agent_id, error=str(exc))



class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    system_prompt: str = Field(..., min_length=1)


class AgentPatch(BaseModel):
    name: str | None = None
    system_prompt: str | None = None
    is_active: bool | None = None
    model: str | None = None
    model_api_key: str | None = None  # write-only; stored in agent_secrets


@router.get("/agent")
async def get_me(current: dict = Depends(get_current_agent)) -> dict:
    secrets = await AgentService.get_secrets(current["id"])
    return _serialize(current, has_model_key=MODEL_API_KEY in secrets)


@router.get("/agent/models")
async def list_models(_: dict = Depends(get_current_agent)) -> list[dict]:
    """The models an agent can be set to (free platform default + BYO-key options)."""
    return CATALOG

@router.post("/agents", status_code=201)
async def create_agent(
    body: AgentCreate,
    user: dict = Depends(get_auth_user),
) -> dict:
    row = await AgentService.create(user["sub"], body.name, body.system_prompt)
    # Scaffold the agent's volume (crate + workspace) in the background so create
    # returns immediately; the builder re-scaffolds lazily on first use if needed.
    task = asyncio.create_task(_init_volume(row["id"]))
    _init_tasks.add(task)
    task.add_done_callback(_init_tasks.discard)
    return _serialize(row)

@router.patch("/agent")
async def patch_me(
    body: AgentPatch,
    current: dict = Depends(get_current_agent),
) -> dict:
    updates = body.model_dump(exclude_none=True)

    # The api key is write-only: store (or clear) it in agent_secrets, don't persist
    # it on the agent row. An empty string clears it.
    api_key = updates.pop("model_api_key", None)
    if api_key is not None:
        if api_key.strip():
            await AgentService.upsert_secret(current["id"], MODEL_API_KEY, api_key.strip())
        else:
            await AgentService.delete_secret(current["id"], MODEL_API_KEY)

    updated = await AgentService.update(current["id"], updates) if updates else current
    AgentContext.invalidate_cache(current["id"])
    secrets = await AgentService.get_secrets(current["id"])
    return _serialize(updated or current, has_model_key=MODEL_API_KEY in secrets)


@router.delete("/agent", status_code=204)
async def delete_me(current: dict = Depends(get_current_agent)) -> None:
    agent_id = current["id"]
    # Drop recurring schedules' native pg_cron jobs first — the DB cascade
    # removes their rows, but the cron.job entries have no FK to cascade.
    scheduled = await ScheduledMessageService.list_for_agent(agent_id)
    for row in scheduled:
        if row.get("trigger") == "cron":
            await ScheduledMessageService.unschedule_cron_job(row["id"])
    await AgentService.delete(agent_id)
    # Remove the agent's volume (crate, workspace data, deployed wasm).
    shutil.rmtree(Path(settings.volumes_base_path) / agent_id, ignore_errors=True)
    AgentContext.invalidate_cache(agent_id)
