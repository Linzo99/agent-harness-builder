from __future__ import annotations

import json
from pathlib import Path

import yaml
from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_agent
from app.config import settings
from app.services.database import UsageService

router = APIRouter()


def _volumes(agent_id: str) -> Path:
    return Path(settings.volumes_base_path) / agent_id


@router.get("/agent/usage")
async def get_usage(current: dict = Depends(get_current_agent)) -> dict:
    return await UsageService.summary(current["id"])


@router.get("/agent/events")
async def get_events(current: dict = Depends(get_current_agent), limit: int = 100) -> list:
    from app.services.database import EventService
    return await EventService.recent(current["id"], limit=limit)


@router.get("/agent/tools")
async def get_tools(current: dict = Depends(get_current_agent)) -> list:
    path = _volumes(current["id"]) / "data" / "tools.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text())
    return data.get("tools", data) if isinstance(data, dict) else data


@router.get("/agent/webhooks")
async def get_webhooks(current: dict = Depends(get_current_agent)) -> dict:
    path = _volumes(current["id"]) / "webhooks.yaml"
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}
