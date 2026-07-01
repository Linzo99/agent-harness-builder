from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.v1.deps import get_current_agent
from app.services.database import AgentService

router = APIRouter()


class SecretBody(BaseModel):
    value: str


@router.get("/agent/secrets")
async def list_secrets(current: dict = Depends(get_current_agent)) -> list[dict]:
    return await AgentService.list_secrets(current["id"])


@router.put("/agent/secrets/{name}")
async def upsert_secret(
    name: str,
    body: SecretBody,
    current: dict = Depends(get_current_agent),
) -> dict:
    await AgentService.upsert_secret(current["id"], name, body.value)
    return {"name": name}


@router.delete("/agent/secrets/{name}", status_code=204)
async def delete_secret(
    name: str,
    current: dict = Depends(get_current_agent),
) -> None:
    await AgentService.delete_secret(current["id"], name)
