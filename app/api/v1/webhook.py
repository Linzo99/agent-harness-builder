"""Webhook ingestion API."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request

from app.services.agent.channel.webhook import WebhookService
from app.utils.logger import get_logger

router = APIRouter(prefix="/api/v1/webhook", tags=["webhook"])
logger = get_logger(__name__)


@router.post("/{agent_id}/{integration}")
async def ingest_webhook(agent_id: str, integration: str, request: Request):
    body = await request.body()
    headers = dict(request.headers)

    try:
        payload = json.loads(body) if body else {}
    except json.JSONDecodeError as exc:
        logger.warning("webhook_invalid_json", agent_id=agent_id,
                       integration=integration, error=str(exc))
        raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}")

    try:
        status = await WebhookService.handle(agent_id, integration, body, payload, headers)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    return {"status": status}
