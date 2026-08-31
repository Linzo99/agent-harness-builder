from __future__ import annotations

from app.utils.crypto import encrypt_secret, safe_decrypt_secret

from ._client import get_client, _one


def _decrypt_secret_rows(rows: list[dict]) -> dict[str, str]:
    """Decrypt {name, value} rows into a dict, skipping any that fail to decrypt."""
    out: dict[str, str] = {}
    for r in rows:
        value = safe_decrypt_secret(r["value"], name=r["name"])
        if value is not None:
            out[r["name"]] = value
    return out


class AgentService:

    @classmethod
    async def get_by_id(cls, agent_id: str) -> dict | None:
        db = await get_client()
        res = await db.table("agents").select("*").eq("id", agent_id).limit(1).execute()
        return _one(res)

    @classmethod
    async def get_by_id_for_owner(cls, agent_id: str, auth_user_id: str) -> dict | None:
        db = await get_client()
        res = await (
            db.table("agents")
            .select("*")
            .eq("id", agent_id)
            .eq("auth_user_id", auth_user_id)
            .limit(1)
            .execute()
        )
        return _one(res)

    @classmethod
    async def get_with_data(
        cls, agent_id: str
    ) -> tuple[dict, dict[str, str], list[dict], list[dict]] | tuple[None, dict, list, list]:
        """Fetch an active agent, its secrets, knowledge state, composio connections, and active MCP servers."""
        db = await get_client()
        res = await (
            db.table("agents")
            .select(
                "*, agent_secrets(name, value), agent_knowledge_bases(is_active, sources), "
                "agent_composio_auth(name, auth_config_id, presets), "
                "agent_mcp_servers(*)"
            )
            .eq("id", agent_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )

        row = _one(res)
        if not row:
            return None, {}, [], []

        kbs = row.pop("agent_knowledge_bases", None) or []
        # KB rows use "is_active"; sources inside the JSONB use "active"
        row["has_knowledge"] = any(
            src.get("active")
            for kb in kbs if kb.get("is_active")
            for src in (kb.get("sources") or [])
        )
        composio_connections = row.pop("agent_composio_auth", None) or []
        secrets = _decrypt_secret_rows(row.pop("agent_secrets", None) or [])
        mcp_servers = [s for s in (row.pop("agent_mcp_servers", None) or []) if s.get("is_active")]

        return row, secrets, composio_connections, mcp_servers

    @classmethod
    async def create(cls, auth_user_id: str, name: str, system_prompt: str) -> dict:
        db = await get_client()
        res = await (
            db.table("agents")
            .insert({
                "auth_user_id": auth_user_id,
                "name": name,
                "system_prompt": system_prompt,
                "is_active": True,
            })
            .execute()
        )
        return res.data[0]

    @classmethod
    async def update(cls, agent_id: str, updates: dict) -> dict | None:
        db = await get_client()
        res = await db.table("agents").update(updates).eq("id", agent_id).execute()
        return _one(res)

    @classmethod
    async def delete(cls, agent_id: str) -> None:
        db = await get_client()
        await db.table("agents").delete().eq("id", agent_id).execute()

    # ── secrets ───────────────────────────────────────────────────────────────

    @classmethod
    async def get_secrets(cls, agent_id: str) -> dict[str, str]:
        db = await get_client()
        res = await (
            db.table("agent_secrets")
            .select("name, value")
            .eq("agent_id", agent_id)
            .execute()
        )
        return _decrypt_secret_rows(res.data or [])

    @classmethod
    async def list_secrets(cls, agent_id: str) -> list[dict]:
        secrets = await cls.get_secrets(agent_id)
        return [{"name": name} for name in sorted(secrets)]

    @classmethod
    async def find_owner_secret(cls, auth_user_id: str, name: str) -> str | None:
        """A decrypted secret by name across all of an owner's agents (first match).

        Used for per-owner credentials stored per-agent (e.g. WAMCP_SECRET_KEY):
        connecting a second agent reuses the owner's existing key.
        """
        db = await get_client()
        res = await (
            db.table("agent_secrets")
            .select("value, agents!inner(auth_user_id)")
            .eq("agents.auth_user_id", auth_user_id)
            .eq("name", name)
            .limit(1)
            .execute()
        )
        row = _one(res)
        return safe_decrypt_secret(row["value"], name=name) if row else None

    @classmethod
    async def upsert_secret(cls, agent_id: str, name: str, value: str) -> None:
        db = await get_client()
        await (
            db.table("agent_secrets")
            .upsert({"agent_id": agent_id, "name": name, "value": encrypt_secret(value)})
            .execute()
        )

    @classmethod
    async def _owner_agent_ids(cls, auth_user_id: str) -> list[str]:
        db = await get_client()
        res = await (
            db.table("agents").select("id").eq("auth_user_id", auth_user_id).execute()
        )
        return [r["id"] for r in (res.data or [])]

    @classmethod
    async def upsert_owner_secret(cls, auth_user_id: str, name: str, value: str) -> None:
        """Write a secret to every agent of an owner (one encrypted row each).

        For per-owner / per-tenant credentials that must stay identical across all the
        owner's agents (e.g. the WaMCP webhook signing secret): rotating in one place
        propagates the new value everywhere the send/verify paths read it.
        """
        ids = await cls._owner_agent_ids(auth_user_id)
        if not ids:
            return
        enc = encrypt_secret(value)
        db = await get_client()
        await (
            db.table("agent_secrets")
            .upsert([{"agent_id": aid, "name": name, "value": enc} for aid in ids])
            .execute()
        )

    @classmethod
    async def delete_owner_secret(cls, auth_user_id: str, name: str) -> None:
        """Remove a secret from every agent of an owner."""
        ids = await cls._owner_agent_ids(auth_user_id)
        if not ids:
            return
        db = await get_client()
        await (
            db.table("agent_secrets").delete().eq("name", name).in_("agent_id", ids).execute()
        )

    @classmethod
    async def delete_secret(cls, agent_id: str, name: str) -> None:
        db = await get_client()
        await (
            db.table("agent_secrets")
            .delete()
            .eq("agent_id", agent_id)
            .eq("name", name)
            .execute()
        )
