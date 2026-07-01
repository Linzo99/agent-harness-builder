from __future__ import annotations

from app.utils.crypto import decrypt_secret, encrypt_secret

from ._client import get_client, _one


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
        secrets = {r["name"]: decrypt_secret(r["value"]) for r in row.pop("agent_secrets", None) or []}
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
        return {r["name"]: decrypt_secret(r["value"]) for r in (res.data or [])}

    @classmethod
    async def list_secrets(cls, agent_id: str) -> list[dict]:
        secrets = await cls.get_secrets(agent_id)
        return [{"name": name} for name in sorted(secrets)]

    @classmethod
    async def upsert_secret(cls, agent_id: str, name: str, value: str) -> None:
        db = await get_client()
        await (
            db.table("agent_secrets")
            .upsert({"agent_id": agent_id, "name": name, "value": encrypt_secret(value)})
            .execute()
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
