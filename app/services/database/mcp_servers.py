from __future__ import annotations

from ._client import get_client, _one


class McpServerService:

    @classmethod
    async def list(cls, agent_id: str) -> list[dict]:
        db = await get_client()
        res = await (
            db.table("agent_mcp_servers")
            .select("id, name, description, url, auth_type, auth_header, auth_secret, extra_headers, is_active, created_at")
            .eq("agent_id", agent_id)
            .order("created_at")
            .execute()
        )
        return res.data or []

    @classmethod
    async def create(cls, agent_id: str, data: dict) -> dict:
        db = await get_client()
        res = await (
            db.table("agent_mcp_servers")
            .insert({"agent_id": agent_id, **data})
            .execute()
        )
        return _one(res)

    @classmethod
    async def update(cls, agent_id: str, server_id: str, updates: dict) -> dict | None:
        db = await get_client()
        res = await (
            db.table("agent_mcp_servers")
            .update(updates)
            .eq("id", server_id)
            .eq("agent_id", agent_id)
            .execute()
        )
        return _one(res)

    @classmethod
    async def delete(cls, agent_id: str, server_id: str) -> None:
        db = await get_client()
        await (
            db.table("agent_mcp_servers")
            .delete()
            .eq("id", server_id)
            .eq("agent_id", agent_id)
            .execute()
        )
