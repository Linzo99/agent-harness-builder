from __future__ import annotations

from ._client import get_client, _one


class ComposioAuthService:

    @classmethod
    async def list_by_agent(cls, agent_id: str) -> list[dict]:
        db = await get_client()
        res = await (
            db.table("agent_composio_auth")
            .select("*")
            .eq("agent_id", agent_id)
            .order("created_at", desc=False)
            .execute()
        )
        return res.data or []

    @classmethod
    async def list_by_user(cls, auth_user_id: str) -> list[dict]:
        db = await get_client()
        res = await (
            db.table("agent_composio_auth")
            .select("*")
            .eq("auth_user_id", auth_user_id)
            .order("created_at", desc=False)
            .execute()
        )
        return res.data or []

    @classmethod
    async def get(cls, auth_user_id: str, name: str) -> dict | None:
        db = await get_client()
        res = await (
            db.table("agent_composio_auth")
            .select("*")
            .eq("auth_user_id", auth_user_id)
            .eq("name", name)
            .limit(1)
            .execute()
        )
        return _one(res)

    @classmethod
    async def upsert(
        cls,
        auth_user_id: str,
        auth_config_id: str,
        name: str,
        details: dict | None = None,
        presets: dict | None = None,
    ) -> dict | None:
        db = await get_client()
        payload: dict = {
            "auth_user_id": auth_user_id,
            "auth_config_id": auth_config_id,
            "name": name,
            "details": details or {},
            "presets": presets or {},
            "updated_at": "now()",
        }
        res = await (
            db.table("agent_composio_auth")
            .upsert(payload, on_conflict="auth_user_id,name")
            .execute()
        )
        return _one(res)

    @classmethod
    async def delete(cls, auth_user_id: str, name: str) -> None:
        db = await get_client()
        await (
            db.table("agent_composio_auth")
            .delete()
            .eq("auth_user_id", auth_user_id)
            .eq("name", name)
            .execute()
        )
