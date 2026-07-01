from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.v1.deps import get_current_agent
from app.services.database import MessageService, ConversationService

router = APIRouter()


class PauseBody(BaseModel):
    minutes: int = 10


@router.get("/agent/conversations")
async def list_conversations(
    current: dict = Depends(get_current_agent),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list:
    return await ConversationService.list(current["id"], limit=limit, offset=offset)


@router.get("/agent/conversations/{user_phone}/messages")
async def get_messages(
    user_phone: str,
    current: dict = Depends(get_current_agent),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    desc: bool = Query(True),
) -> list:
    return await MessageService.get_conversation(current["id"], user_phone, limit=limit, offset=offset, desc=desc)


@router.get("/agent/conversations/{user_phone}/status")
async def conv_status(
    user_phone: str,
    current: dict = Depends(get_current_agent),
) -> dict:
    return {"is_paused": await ConversationService.is_paused(current["id"], user_phone)}


@router.post("/agent/conversations/{user_phone}/pause", status_code=204)
async def pause_conv(
    user_phone: str,
    body: PauseBody,
    current: dict = Depends(get_current_agent),
) -> None:
    await ConversationService.pause(current["id"], user_phone, body.minutes)


@router.post("/agent/conversations/{user_phone}/resume", status_code=204)
async def resume_conv(
    user_phone: str,
    current: dict = Depends(get_current_agent),
) -> None:
    await ConversationService.resume(current["id"], user_phone)
