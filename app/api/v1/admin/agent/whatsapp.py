"""WhatsApp connection settings — links an agent to a WaMCP WABA (client).

Flow (owner-facing, authed by Supabase JWT + X-Agent-Id):
- GET  /agent/whatsapp          → connection status + the owner's available WABAs
- POST /agent/whatsapp/connect  → ensure the owner has a WaMCP key, register a new
                                   WABA client, link it, return the embed-signup URL
- POST /agent/whatsapp/link     → link an existing WABA to this agent
- DELETE /agent/whatsapp        → unlink

The WaMCP tenant api key is per owner but stored per agent (agent_secrets /
WAMCP_SECRET_KEY, encrypted) so the send path can read it from ctx.secrets.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel

from app.api.v1.deps import CurrentAgent, _bearer
from app.config import settings
from app.services.database import AgentService, ChannelConnectionService
from app.services.database._client import get_client
from app.services.channels.whatsapp.utils.wamcp import (
    WAMCP_SECRET_KEY, WAMCP_WEBHOOK_SECRET, WaMCPAdmin, WaMCPCredentials, WaMCPError,
)

router = APIRouter()

_CHANNEL = "whatsapp"


def _channel_webhook_url(agent_id: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/api/v1/channels/{_CHANNEL}/{agent_id}"


async def _sync_webhook_secret(agent: dict) -> None:
    """Copy the owner's existing webhook secret onto this agent, if there is one.

    Signature verification is opt-in — the owner generates the secret explicitly (see
    the /webhook-secret endpoint). But the secret is per-tenant, so a *newly* connected
    agent must inherit whatever the owner already chose. No WaMCP call, no rotation:
    just mirror a sibling's value so this agent verifies consistently. A no-op when the
    owner hasn't generated one.
    """
    if await WaMCPCredentials.get_webhook_secret(agent["id"]):
        return
    existing = await AgentService.find_owner_secret(agent["auth_user_id"], WAMCP_WEBHOOK_SECRET)
    if existing:
        await WaMCPCredentials.store_webhook_secret(agent["id"], existing)


async def _wire_webhook(agent: dict, key: str, client_id: str, *, register: bool) -> None:
    """Point the client's webhook at this agent's channel endpoint, sync the (opt-in)
    signing secret onto it, and (if it has credentials) register it with Meta.
    Best-effort registration — a pending client can't register until embedded signup
    completes."""
    await _sync_webhook_secret(agent)
    await WaMCPAdmin.update_client(key, client_id, webhook_url=_channel_webhook_url(agent["id"]))
    if register:
        await WaMCPAdmin.register_webhook(key, client_id)


async def _has_tenant(auth_user_id: str) -> bool:
    """Is this owner a WaMCP tenant? (shared Supabase — read the tenants table)."""
    db = await get_client()
    res = await (
        db.table("tenants").select("id").eq("supabase_user_id", auth_user_id).limit(1).execute()
    )
    return bool(res.data)


class ConnectBody(BaseModel):
    display_name: str | None = None
    external_id: str | None = None
    # Direct setup — supply Meta credentials instead of embedded signup.
    waba_id: str | None = None
    phone_number_id: str | None = None
    access_token: str | None = None


class LinkBody(BaseModel):
    client_id: str


class ApiKeyBody(BaseModel):
    api_key: str


async def _tenant_owner(tenant_id: str) -> str | None:
    """The supabase_user_id that owns a WaMCP tenant (shared Supabase)."""
    db = await get_client()
    res = await (
        db.table("tenants").select("supabase_user_id").eq("id", tenant_id).limit(1).execute()
    )
    return res.data[0]["supabase_user_id"] if res.data else None


def _client_view(c: dict) -> dict:
    """Trim a WaMCP client to the fields the UI needs (no tokens)."""
    return {
        "id": c.get("id"),
        "display_name": c.get("display_name"),
        "phone_number_id": c.get("phone_number_id"),
        "waba_id": c.get("waba_id"),
        "is_active": c.get("is_active"),
        "signup_status": c.get("signup_status"),
    }


async def _ensure_key(agent: dict, jwt: str) -> str:
    """Return the owner's WaMCP api key, keyed on tenant existence (the source of truth).

    A stored key alone is not trusted — the tenant may have been deleted, or the key
    may be from a failed attempt. The shared `tenants` table decides:

    - No tenant  → provision (creates the tenant + mints a key), overwriting any stale key.
    - Tenant     → reuse the stored key (this agent, or another of the owner's), else
                   rotate to mint one (the plaintext isn't retrievable otherwise).
    """
    owner = agent["auth_user_id"]

    if not await _has_tenant(owner):
        resp = await WaMCPAdmin.provision(jwt, agent.get("name") or "Agent")
        key = resp.get("api_key")
        if not key:
            raise HTTPException(status_code=502, detail="WaMCP provision returned no api key")
        await WaMCPCredentials.store(agent["id"], key)
        return key

    key = await WaMCPCredentials.get(agent["id"]) or await AgentService.find_owner_secret(
        owner, WAMCP_SECRET_KEY
    )
    if not key:
        resp = await WaMCPAdmin.rotate_key(jwt)
        key = resp.get("api_key")
        if not key:
            raise HTTPException(status_code=502, detail="WaMCP rotate returned no api key")
    await WaMCPCredentials.store(agent["id"], key)
    return key


@router.get("/agent/whatsapp")
async def get_status(current: CurrentAgent) -> dict:
    account_ref = await ChannelConnectionService.get(current["id"], _CHANNEL)
    # Read-only: this agent's key, else the owner's from another agent. No provision.
    key = await WaMCPCredentials.get(current["id"]) or await AgentService.find_owner_secret(
        current["auth_user_id"], WAMCP_SECRET_KEY
    )
    clients: list[dict] = []
    if key:
        try:
            clients = [_client_view(c) for c in await WaMCPAdmin.list_clients(key)]
        except WaMCPError:
            clients = []
    waba = next((c for c in clients if c["id"] == account_ref), None)
    return {
        "connected": account_ref is not None,
        "account_ref": account_ref,
        "waba": waba,
        "clients": clients,
        "has_key": key is not None,
        "has_tenant": await _has_tenant(current["auth_user_id"]),
        # Webhook signature verification is opt-in; enabled once a secret is stored.
        "signing_enabled": await WaMCPCredentials.get_webhook_secret(current["id"]) is not None,
    }


@router.post("/agent/whatsapp/provision")
async def provision(
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Create the owner's WaMCP tenant (and mint/store its key). Prerequisite for connecting."""
    jwt = credentials.credentials if credentials else ""
    try:
        await _ensure_key(current, jwt)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {"has_tenant": True, "has_key": True}


@router.post("/agent/whatsapp/connect")
async def connect(
    body: ConnectBody,
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    jwt = credentials.credentials if credentials else ""
    try:
        key = await _ensure_key(current, jwt)
        client = await WaMCPAdmin.add_client(
            key,
            body.display_name or current.get("name") or "WhatsApp",
            waba_id=body.waba_id,
            phone_number_id=body.phone_number_id,
            access_token=body.access_token,
            external_id=body.external_id,
        )
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    client_id = client.get("id")
    if not client_id:
        raise HTTPException(status_code=502, detail="WaMCP add_client returned no id")

    manual = bool(body.waba_id and body.access_token)
    # Point the client's webhook at this agent's endpoint. Register with Meta only
    # for direct setup (a pending embed client has no token yet — signup handles it).
    try:
        await _wire_webhook(current, key, client_id, register=manual)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=f"Webhook setup failed: {exc}")

    await ChannelConnectionService.set(current["id"], _CHANNEL, client_id)

    # Embedded path (no manual creds): the signup URL comes from a separate
    # endpoint, not from add_client. Surface failures instead of swallowing them.
    embed_url = client.get("embed_signup_url")
    if not manual and not embed_url:
        try:
            link = await WaMCPAdmin.get_signup_link(key, client_id)
        except WaMCPError as exc:
            raise HTTPException(status_code=502, detail=f"Signup link failed: {exc}")
        embed_url = link.get("url") or link.get("signup_url") or link.get("embed_signup_url")
    return {"client_id": client_id, "embed_signup_url": embed_url}


@router.post("/agent/whatsapp/signup-link")
async def signup_link(
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Fresh embedded-signup URL for the currently linked client (re-run signup)."""
    account_ref = await ChannelConnectionService.get(current["id"], _CHANNEL)
    if not account_ref:
        raise HTTPException(status_code=404, detail="No WhatsApp client linked")
    jwt = credentials.credentials if credentials else ""
    try:
        key = await _ensure_key(current, jwt)
        link = await WaMCPAdmin.get_signup_link(key, account_ref)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=f"Signup link failed: {exc}")
    url = link.get("url") or link.get("signup_url") or link.get("embed_signup_url")
    if not url:
        raise HTTPException(status_code=502, detail="WaMCP returned no signup url")
    return {"url": url}


@router.post("/agent/whatsapp/link")
async def link(
    body: LinkBody,
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    jwt = credentials.credentials if credentials else ""
    try:
        key = await _ensure_key(current, jwt)
        client = await WaMCPAdmin.get_client(key, body.client_id)
        if not client.get("id"):
            raise HTTPException(status_code=404, detail="Unknown WhatsApp client")
        # Existing client already has credentials → point its webhook here and register.
        await _wire_webhook(current, key, body.client_id, register=True)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    await ChannelConnectionService.set(current["id"], _CHANNEL, body.client_id)
    return {"connected": True, "account_ref": body.client_id}


@router.post("/agent/whatsapp/register-webhook")
async def register_webhook(
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Re-point and register the linked client's webhook at this agent's endpoint."""
    account_ref = await ChannelConnectionService.get(current["id"], _CHANNEL)
    if not account_ref:
        raise HTTPException(status_code=404, detail="No WhatsApp client linked")
    jwt = credentials.credentials if credentials else ""
    try:
        key = await _ensure_key(current, jwt)
        await _wire_webhook(current, key, account_ref, register=True)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=f"Webhook registration failed: {exc}")
    return {"webhook_url": _channel_webhook_url(current["id"])}


@router.post("/agent/whatsapp/api-key")
async def set_api_key(body: ApiKeyBody, current: CurrentAgent) -> dict:
    """Store an existing WaMCP api key the owner already created (e.g. in the WaMCP app).

    The key is only shown once at creation and can't be read back, so users who set up
    their tenant elsewhere paste it here. We verify it's valid and belongs to this
    owner's tenant before storing it (encrypted) in agent_secrets.
    """
    key = body.api_key.strip()
    if not key:
        raise HTTPException(status_code=400, detail="API key is required")
    try:
        me = await WaMCPAdmin.get_me(key)
    except WaMCPError:
        raise HTTPException(status_code=400, detail="Invalid API key")
    tenant_id = me.get("id")
    if not tenant_id or await _tenant_owner(tenant_id) != current["auth_user_id"]:
        raise HTTPException(status_code=403, detail="This API key belongs to a different account")
    await WaMCPCredentials.store(current["id"], key)
    return {"has_key": True}


@router.post("/agent/whatsapp/rotate-key")
async def rotate_api_key(
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Mint a fresh WaMCP api key for the owner's tenant and store it.

    Fallback for owners who created their tenant elsewhere and no longer have the
    key to paste. Destructive: rotating invalidates the tenant's previous key, so
    any other client already using it stops working.
    """
    jwt = credentials.credentials if credentials else ""
    try:
        resp = await WaMCPAdmin.rotate_key(jwt)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    key = resp.get("api_key")
    if not key:
        raise HTTPException(status_code=502, detail="WaMCP rotate returned no api key")
    await WaMCPCredentials.store(current["id"], key)
    return {"has_key": True}


@router.post("/agent/whatsapp/webhook-secret")
async def generate_webhook_secret(
    current: CurrentAgent,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Generate (or rotate) the tenant's webhook signing secret and enable verification.

    Opt-in — WaMCP doesn't sign until this exists. The secret is per-tenant, so the new
    value is mirrored onto every one of the owner's agents; they all then verify against
    the same secret WaMCP signs with.
    """
    jwt = credentials.credentials if credentials else ""
    try:
        key = await _ensure_key(current, jwt)
        resp = await WaMCPAdmin.rotate_webhook_secret(key)
    except WaMCPError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    secret = resp.get("webhook_secret")
    if not secret:
        raise HTTPException(status_code=502, detail="WaMCP returned no webhook secret")
    await WaMCPCredentials.store_webhook_secret_for_owner(current["auth_user_id"], secret)
    return {"signing_enabled": True}


@router.delete("/agent/whatsapp/webhook-secret", status_code=204)
async def delete_webhook_secret(current: CurrentAgent) -> None:
    """Stop verifying signatures: drop the stored secret from all the owner's agents.

    WaMCP keeps its tenant secret and may keep signing; we simply no longer check it.
    """
    await WaMCPCredentials.delete_webhook_secret_for_owner(current["auth_user_id"])


@router.delete("/agent/whatsapp", status_code=204)
async def disconnect(current: CurrentAgent) -> None:
    await ChannelConnectionService.delete(current["id"], _CHANNEL)
