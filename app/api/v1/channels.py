import json

from fastapi import APIRouter, HTTPException, Request

from app.services.channels import registry
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/channels")


@router.post("/{channel}/{agent_id}")
async def channel_webhook(channel: str, agent_id: str, request: Request):
    ch = registry.get(channel)
    if ch is None:
        raise HTTPException(status_code=404, detail=f"Unknown channel: {channel!r}")

    raw = await request.body()
    if not ch.verify_signature(request.headers, raw):
        logger.warning("channel_signature_rejected", channel=channel, agent_id=agent_id)
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    logger.debug("channel_event", channel=channel, type="inbound", agent_id=agent_id)
    result = await ch.handle_event(agent_id, body)
    return {"status": "ok", **({"response": result} if result is not None else {})}
