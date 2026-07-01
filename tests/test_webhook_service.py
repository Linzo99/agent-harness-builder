"""Tests for the config-driven webhook ingestion service (WebhookService)."""
import base64
import hashlib
import hmac

import pytest

from app.services.agent.channel.webhook import WebhookService

SECRET = "whsec_test_123"


def _sign(body: bytes, timestamp: str, secret: str = SECRET, encoding: str = "hex") -> str:
    signed = f"{timestamp}.".encode() + body
    mac = hmac.new(secret.encode(), signed, hashlib.sha256)
    return mac.hexdigest() if encoding == "hex" else base64.b64encode(mac.digest()).decode()


def _stripe_config(encoding: str = "hex") -> dict:
    return {
        "secret_env": "STRIPE_SECRET",
        "signature": {
            "header": "stripe-signature",
            "header_regex": r"t=(?P<timestamp>[^,]+),v1=(?P<signature>[^,]+)",
            "payload_template": "{timestamp}.{body}",
            "encoding": encoding,
        },
        "event_field": "type",
        "user_phone_field": "data.phone",
        "events": {
            "payment.succeeded": {"handler": "tool", "tool_name": "record_payment"},
            "*": {"handler": "agent"},
        },
    }


# Standard Webhooks (Svix-style): signs `{id}.{timestamp}.{body}`, key = base64-decoded
# `whsec_…` secret, sig = base64(HMAC-SHA256), header `webhook-signature: v1,<sig> …`.
SW_RAW_KEY = b"0123456789abcdef01234567"          # 24 raw key bytes
SW_SECRET = "whsec_" + base64.b64encode(SW_RAW_KEY).decode()


def _sw_config() -> dict:
    return {
        "secret_env": "SW_SECRET",
        "signature": {
            "header": "webhook-signature",
            "header_regex": r"v1,(?P<signature>[A-Za-z0-9+/=]+)",
            "payload_template": "{header:webhook-id}.{header:webhook-timestamp}.{body}",
            "encoding": "base64",
            "secret_encoding": "base64",
        },
        "event_field": "type",
        "events": {"*": {"handler": "agent"}},
    }


def _sw_sign(body: bytes, msg_id: str, ts: str, raw_key: bytes = SW_RAW_KEY) -> str:
    signed = f"{msg_id}.{ts}.".encode() + body
    return base64.b64encode(hmac.new(raw_key, signed, hashlib.sha256).digest()).decode()


# ── signature verification ────────────────────────────────────────────────────

def test_valid_signature_passes():
    body = b'{"type":"payment.succeeded"}'
    header = f"t=1700000000,v1={_sign(body, '1700000000')}"
    assert WebhookService.verify_signature(
        body, _stripe_config(), {"STRIPE_SECRET": SECRET}, {"stripe-signature": header}
    )


def test_tampered_signature_fails():
    body = b'{"type":"payment.succeeded"}'
    assert not WebhookService.verify_signature(
        body, _stripe_config(), {"STRIPE_SECRET": SECRET}, {"stripe-signature": "t=1,v1=deadbeef"}
    )


def test_tampered_body_fails():
    body = b'{"type":"payment.succeeded"}'
    header = f"t=1,v1={_sign(body, '1')}"
    forged = b'{"type":"payment.succeeded","amount":999999}'
    assert not WebhookService.verify_signature(
        forged, _stripe_config(), {"STRIPE_SECRET": SECRET}, {"stripe-signature": header}
    )


def test_missing_secret_fails_closed():
    """Signature configured but secret not provisioned → REJECT (fail closed)."""
    body = b'{"type":"x"}'
    header = f"t=1,v1={_sign(body, '1')}"
    assert not WebhookService.verify_signature(
        body, _stripe_config(), {}, {"stripe-signature": header}
    )


def test_no_signature_block_is_opt_out():
    """No signature config → verification opted out, accepted."""
    config = {"event_field": "type", "events": {}}
    assert WebhookService.verify_signature(b"anything", config, {}, {})


def test_missing_header_fails():
    body = b'{"type":"x"}'
    assert not WebhookService.verify_signature(
        body, _stripe_config(), {"STRIPE_SECRET": SECRET}, {}
    )


def test_base64_encoding_supported():
    body = b'{"type":"x"}'
    header = f"t=1,v1={_sign(body, '1', encoding='base64')}"
    assert WebhookService.verify_signature(
        body, _stripe_config("base64"), {"STRIPE_SECRET": SECRET}, {"stripe-signature": header}
    )


# ── generalized signature axes (algorithm / secret encoding / headers / rotation) ──

def test_sha1_algorithm():
    cfg = {"secret_env": "S", "signature": {
        "header": "x-sig", "header_regex": r"sha1=(?P<signature>.+)",
        "payload_template": "{body}", "algorithm": "sha1", "encoding": "hex"}}
    body = b'{"a":1}'
    expected = hmac.new(SECRET.encode(), body, hashlib.sha1).hexdigest()
    assert WebhookService.verify_signature(body, cfg, {"S": SECRET}, {"x-sig": f"sha1={expected}"})


def test_unknown_algorithm_rejected():
    cfg = {"secret_env": "S", "signature": {
        "header": "x", "header_regex": r"(?P<signature>.+)", "algorithm": "md5"}}
    assert not WebhookService.verify_signature(b"x", cfg, {"S": "k"}, {"x": "deadbeef"})


def test_standard_webhooks_signature():
    body = b'{"type":"user.created"}'
    msg_id, ts = "msg_2x9", "1700000000"
    sig = _sw_sign(body, msg_id, ts)
    headers = {
        "webhook-id": msg_id,
        "webhook-timestamp": ts,
        "webhook-signature": f"v1,{sig}",
    }
    assert WebhookService.verify_signature(body, _sw_config(), {"SW_SECRET": SW_SECRET}, headers)


def test_standard_webhooks_tampered_body_fails():
    body = b'{"type":"user.created"}'
    sig = _sw_sign(body, "id1", "1")
    headers = {"webhook-id": "id1", "webhook-timestamp": "1", "webhook-signature": f"v1,{sig}"}
    forged = b'{"type":"user.created","admin":true}'
    assert not WebhookService.verify_signature(forged, _sw_config(), {"SW_SECRET": SW_SECRET}, headers)


def test_multiple_signatures_accepts_any():
    """Key rotation: header carries several v1,… sigs — one valid is enough."""
    body = b'{"type":"x"}'
    good = _sw_sign(body, "id1", "1")
    headers = {"webhook-id": "id1", "webhook-timestamp": "1",
               "webhook-signature": f"v1,AAAAinvalid v1,{good}"}
    assert WebhookService.verify_signature(body, _sw_config(), {"SW_SECRET": SW_SECRET}, headers)


def test_bad_base64_secret_fails_closed():
    cfg = _sw_config()
    body = b'{"type":"x"}'
    headers = {"webhook-id": "i", "webhook-timestamp": "1", "webhook-signature": "v1,x"}
    # secret_encoding=base64 but the secret isn't valid base64 → reject, don't crash
    assert not WebhookService.verify_signature(body, cfg, {"SW_SECRET": "not!base64!"}, headers)


# ── event extraction ──────────────────────────────────────────────────────────

def test_extract_event_from_body_field():
    assert WebhookService.extract_event_type({"type": "payment.succeeded"}, {}, "type") == "payment.succeeded"


def test_extract_event_nested_dot_path():
    assert WebhookService.extract_event_type({"data": {"kind": "ping"}}, {}, "data.kind") == "ping"


def test_extract_event_from_header():
    assert WebhookService.extract_event_type({}, {"x-event": "push"}, "header:x-event") == "push"


def test_extract_event_missing_is_unknown():
    assert WebhookService.extract_event_type({"a": 1}, {}, "missing.path") == "unknown"


def test_extract_field_returns_none_when_missing():
    assert WebhookService._extract_field({"a": 1}, {}, "b.c") is None
    assert WebhookService._extract_field({}, {"x": "y"}, "header:absent") is None
    assert WebhookService._extract_field({}, {}, "") is None


async def test_dispatch_drops_when_no_user_phone():
    """Real dispatch: no end-user phone → return without messaging anyone."""
    # Would raise if it tried to reach the DB / agent; the guard short-circuits first.
    await WebhookService._dispatch_to_agent("cust_1", "whatsapp", "stripe", "evt", {}, None)


# ── routing (catch-all is optional) ──────────────────────────────────────────

def test_route_exact_match():
    events = {"a": {"handler": "tool"}, "*": {"handler": "agent"}}
    assert WebhookService._route(events, "a")["handler"] == "tool"


def test_route_falls_back_to_catch_all():
    events = {"a": {"handler": "tool"}, "*": {"handler": "agent"}}
    assert WebhookService._route(events, "zzz")["handler"] == "agent"


def test_route_none_when_no_catch_all():
    events = {"a": {"handler": "tool"}}
    assert WebhookService._route(events, "zzz") is None


# ── load_config ───────────────────────────────────────────────────────────────

def test_load_config_missing_file(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "volumes_base_path", str(tmp_path))
    assert WebhookService.load_config("nobody") == {}


def test_load_config_reads_yaml(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "volumes_base_path", str(tmp_path))
    cdir = tmp_path / "cust_1"
    cdir.mkdir()
    (cdir / "webhooks.yaml").write_text("integrations:\n  stripe:\n    event_field: type\n")
    assert "stripe" in WebhookService.load_config("cust_1")["integrations"]


# ── handle(): verify → route → dispatch ──────────────────────────────────────

@pytest.fixture
def patched(monkeypatch):
    """Stub DB + dispatch so handle() can be tested in isolation."""
    from unittest.mock import AsyncMock
    from app.services.database import AgentService

    monkeypatch.setattr(AgentService, "get_with_data",
                        AsyncMock(return_value=({"id": "cust_1", "auth_user_id": "cl_1", "whatsapp_number": "+1"}, {"STRIPE_SECRET": SECRET}, [], [])))

    calls = {"tool": [], "agent": []}

    async def _run_tool(cls, agent_id, tool_name, payload, secrets, user_phone=None):
        calls["tool"].append(tool_name)
        return {"success": True, "result": {"ok": True}}

    async def _dispatch(cls, agent_id, channel, integration, event_type, data, user_phone):
        calls["agent"].append((integration, event_type, user_phone))

    monkeypatch.setattr(WebhookService, "_run_tool", classmethod(_run_tool))
    monkeypatch.setattr(WebhookService, "_dispatch_to_agent", classmethod(_dispatch))
    monkeypatch.setattr(WebhookService, "load_config",
                        classmethod(lambda cls, cid: {"integrations": {"stripe": _stripe_config()}}))
    return calls


async def test_handle_routes_to_tool(patched):
    body = b'{"type":"payment.succeeded"}'
    header = f"t=1,v1={_sign(body, '1')}"
    status = await WebhookService.handle(
        "cust_1", "stripe", body, {"type": "payment.succeeded"}, {"stripe-signature": header}
    )
    assert status == "ok"
    assert patched["tool"] == ["record_payment"]


async def test_handle_routes_unknown_to_catch_all_agent(patched):
    import asyncio
    body = b'{"type":"some.other.event","data":{"phone":"+15551230000"}}'
    header = f"t=1,v1={_sign(body, '1')}"
    status = await WebhookService.handle(
        "cust_1", "stripe", body,
        {"type": "some.other.event", "data": {"phone": "+15551230000"}},
        {"stripe-signature": header},
    )
    await asyncio.sleep(0)  # let the background dispatch task run
    assert status == "ok"
    # The end-user phone is pulled from the payload (user_phone_field), not the owner.
    assert patched["agent"] == [("stripe", "some.other.event", "+15551230000")]


async def test_handle_rejects_bad_signature(patched):
    body = b'{"type":"payment.succeeded"}'
    with pytest.raises(PermissionError):
        await WebhookService.handle(
            "cust_1", "stripe", body, {"type": "payment.succeeded"},
            {"stripe-signature": "t=1,v1=bad"},
        )


async def test_handle_ignored_when_no_route(patched, monkeypatch):
    cfg = _stripe_config()
    cfg["events"] = {"payment.succeeded": {"handler": "tool", "tool_name": "x"}}  # no catch-all
    monkeypatch.setattr(WebhookService, "load_config",
                        classmethod(lambda cls, cid: {"integrations": {"stripe": cfg}}))
    body = b'{"type":"unmatched"}'
    header = f"t=1,v1={_sign(body, '1')}"
    status = await WebhookService.handle(
        "cust_1", "stripe", body, {"type": "unmatched"}, {"stripe-signature": header}
    )
    assert status == "ignored"


# ── endpoint: a malformed body must not 500 ──────────────────────────────────

async def test_endpoint_invalid_json_returns_400():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/webhook/cust_1/stripe", content=b"{not json")
    assert resp.status_code == 400
    assert "Invalid JSON" in resp.json()["detail"]
