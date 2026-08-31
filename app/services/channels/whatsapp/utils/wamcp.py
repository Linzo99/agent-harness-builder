"""WaMCP tenant/client admin API — the onboarding side of the WhatsApp integration.

Distinct from WhatsappClient (which sends messages). These are owner-facing
operations against the WaMCP service (https://wamcp.lintech.live):

- provision / rotate_key / get_me authenticate with the owner's Supabase JWT
- client operations (list/add/get) authenticate with the tenant's api key

The tenant api key is stored per agent in agent_secrets under WAMCP_SECRET_KEY
(encrypted at rest) and resolved via WaMCPCredentials.
"""
from __future__ import annotations

import httpx

from app.config import settings
from app.services.database import AgentService
from app.utils.logger import get_logger

logger = get_logger(__name__)

WAMCP_SECRET_KEY = "WAMCP_SECRET_KEY"
WAMCP_WEBHOOK_SECRET = "WAMCP_WEBHOOK_SECRET"


class WaMCPError(Exception):
    """A WaMCP admin call failed (surfaced to the owner)."""


class WaMCPAdmin:
    """Thin async client for WaMCP's tenant/client admin endpoints."""

    @classmethod
    async def _request(cls, method: str, path: str, token: str, json: dict | None = None):
        try:
            async with httpx.AsyncClient(
                base_url=settings.wamcp_base_url,
                timeout=settings.whatsapp_api_timeout,
                headers={"Content-Type": "application/json"},
            ) as client:
                resp = await client.request(
                    method, path, json=json,
                    headers={"Authorization": f"Bearer {token}"},
                )
                resp.raise_for_status()
                return resp.json() if resp.content else {}
        except httpx.HTTPStatusError as exc:
            logger.error("wamcp_admin_http_error", path=path, status=exc.response.status_code)
            raise WaMCPError(f"WaMCP {path} failed ({exc.response.status_code}): {exc.response.text}")
        except Exception as exc:
            logger.error("wamcp_admin_error", path=path, error=str(exc))
            raise WaMCPError(f"WaMCP {path} error: {exc}")

    # ── tenant (Supabase JWT authed) ────────────────────────────────────────
    @classmethod
    async def provision(cls, jwt: str, name: str) -> dict:
        """Create the owner's tenant and mint its api key. Returns {..., api_key}."""
        return await cls._request("POST", "/tenants/provision", jwt, {"name": name})

    @classmethod
    async def rotate_key(cls, jwt: str) -> dict:
        """Rotate the tenant api key. Returns {api_key, message}."""
        return await cls._request("POST", "/tenants/rotate-key", jwt, {})

    @classmethod
    async def rotate_webhook_secret(cls, token: str) -> dict:
        """Generate (or rotate) the tenant's webhook signing secret.

        WaMCP signs each outbound webhook with X-Signature-256 = sha256=HMAC(secret, body).
        The plaintext is only ever returned here, so store it. Authed with the JWT or
        the tenant api key. Returns {webhook_secret}.
        """
        return await cls._request("POST", "/tenants/webhook-secret/rotate", token, {})

    @classmethod
    async def get_me(cls, token: str) -> dict:
        """Tenant profile (works with either the JWT or the api key)."""
        return await cls._request("GET", "/tenants/me", token)

    # ── clients / WABAs (api key authed) ────────────────────────────────────
    @classmethod
    async def list_clients(cls, api_key: str) -> list[dict]:
        return await cls._request("GET", "/clients/", api_key) or []

    @classmethod
    async def add_client(
        cls,
        api_key: str,
        display_name: str,
        *,
        waba_id: str | None = None,
        phone_number_id: str | None = None,
        access_token: str | None = None,
        external_id: str | None = None,
    ) -> dict:
        """Register a WABA client.

        With no credentials, the response carries an `embed_signup_url` for the
        Meta embedded-signup flow. Supplying waba_id/phone_number_id/access_token
        creates an already-connected client (direct setup).
        """
        payload: dict = {"display_name": display_name}
        if waba_id:
            payload["waba_id"] = waba_id
        if phone_number_id:
            payload["phone_number_id"] = phone_number_id
        if access_token:
            payload["access_token"] = access_token
        if external_id:
            payload["external_id"] = external_id
        return await cls._request("POST", "/clients/", api_key, payload)

    @classmethod
    async def get_client(cls, api_key: str, client_id: str) -> dict:
        return await cls._request("GET", f"/clients/{client_id}", api_key)

    @classmethod
    async def get_signup_link(cls, api_key: str, client_id: str) -> dict:
        """The hosted Meta embedded-signup URL for a client. Returns {url, sig}."""
        return await cls._request("GET", f"/clients/{client_id}/signup-link", api_key)

    @classmethod
    async def update_client(
        cls,
        api_key: str,
        client_id: str,
        *,
        display_name: str | None = None,
        external_id: str | None = None,
        webhook_url: str | None = None,
    ) -> dict:
        payload: dict = {}
        if display_name is not None:
            payload["display_name"] = display_name
        if external_id is not None:
            payload["external_id"] = external_id
        if webhook_url is not None:
            payload["webhook_url"] = webhook_url
        return await cls._request("PATCH", f"/clients/{client_id}", api_key, payload)

    @classmethod
    async def register_webhook(cls, api_key: str, client_id: str) -> dict:
        """Register the client's stored webhook_url with Meta (needs the client's token)."""
        return await cls._request("POST", f"/clients/{client_id}/register-webhook", api_key, {})


class WaMCPCredentials:
    """WaMCP credentials, stored encrypted per agent in agent_secrets.

    NB both the api key and the webhook signing secret are **per WaMCP tenant**, not
    per agent — one WaMCP tenant maps to one owner (auth.users.id) and backs all of
    that owner's agents. We store a copy on each agent purely so the send/verify paths
    can read it from ctx.secrets without a cross-agent lookup; the copies are the same
    value. Rotating either credential is a tenant-wide operation (see
    WaMCPAdmin.rotate_key / rotate_webhook_secret), so the connect flow reuses an
    existing copy and only rotates when the owner has none anywhere.
    """

    @classmethod
    async def get(cls, agent_id: str) -> str | None:
        secrets = await AgentService.get_secrets(agent_id)
        return secrets.get(WAMCP_SECRET_KEY)

    @classmethod
    async def store(cls, agent_id: str, api_key: str) -> None:
        await AgentService.upsert_secret(agent_id, WAMCP_SECRET_KEY, api_key)

    # ── webhook signing secret (per tenant; mirrored onto every owner agent) ──
    @classmethod
    async def get_webhook_secret(cls, agent_id: str) -> str | None:
        secrets = await AgentService.get_secrets(agent_id)
        return secrets.get(WAMCP_WEBHOOK_SECRET)

    @classmethod
    async def store_webhook_secret(cls, agent_id: str, secret: str) -> None:
        """Store the secret on a single agent (used to sync a new agent to the owner's)."""
        await AgentService.upsert_secret(agent_id, WAMCP_WEBHOOK_SECRET, secret)

    @classmethod
    async def store_webhook_secret_for_owner(cls, auth_user_id: str, secret: str) -> None:
        """Mirror the tenant's webhook secret onto every one of the owner's agents.

        The secret is one per tenant, so a rotate must land on all of them at once —
        otherwise agents left on the old value would reject legitimately-signed events.
        """
        await AgentService.upsert_owner_secret(auth_user_id, WAMCP_WEBHOOK_SECRET, secret)

    @classmethod
    async def delete_webhook_secret_for_owner(cls, auth_user_id: str) -> None:
        """Drop the stored secret from all the owner's agents (stops local verification)."""
        await AgentService.delete_owner_secret(auth_user_id, WAMCP_WEBHOOK_SECRET)
