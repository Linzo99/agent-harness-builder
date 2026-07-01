"""Tests for the channel webhook endpoints."""
import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch

from app.main import app
from app.services.channels.whatsapp.channel import WhatsAppChannel

META_PAYLOAD = {
    "object": "whatsapp_business_account",
    "entry": [{
        "id": "123",
        "changes": [{
            "value": {
                "messaging_product": "whatsapp",
                "metadata": {"phone_number_id": "test_phone_id"},
                "messages": [{
                    "id": "wamid.test123",
                    "from": "+9991234567",
                    "type": "text",
                    "text": {"body": "Hello"},
                }],
            },
            "field": "messages",
        }],
    }],
}

AGENT_ID = "test-agent-id"
WEBHOOK = f"/api/v1/channels/whatsapp/{AGENT_ID}"


@pytest.fixture
async def client(monkeypatch):
    from app.services.channels import registry
    # Register the channel (lifespan doesn't run in test clients)
    registry.register(WhatsAppChannel)
    monkeypatch.setattr(WhatsAppChannel, "handle_event", AsyncMock(return_value=None))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    registry._channels.pop("whatsapp", None)


async def test_post_webhook_returns_200(client):
    resp = await client.post(WEBHOOK, json={
        "type": "whatsapp",
        "payload": META_PAYLOAD,
    })
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_post_webhook_unknown_client_silent(client):
    """Unknown agent_id must NOT expose an error to the caller."""
    resp = await client.post(f"/api/v1/channels/whatsapp/totally_unknown", json={
        "type": "whatsapp",
        "payload": META_PAYLOAD,
    })
    assert resp.status_code == 200


async def test_post_webhook_missing_event_type(client):
    # The endpoint no longer validates the event type — the channel's
    # handle_event decides; an unrecognised payload is a graceful no-op.
    resp = await client.post(WEBHOOK, json={})
    assert resp.status_code == 200


async def test_post_webhook_non_whatsapp_event(client):
    resp = await client.post(WEBHOOK, json={
        "type": "signup_completed",
        "payload": {},
    })
    assert resp.status_code == 200


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
