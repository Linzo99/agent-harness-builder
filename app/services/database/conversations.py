from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ._client import get_client


class ConversationService:

    @classmethod
    async def list(cls, agent_id: str, limit: int = 50, offset: int = 0) -> list[dict]:
        """Conversations with last-message preview and pause state (list_conversations RPC)."""
        db = await get_client()
        res = await db.rpc(
            "list_conversations",
            {"_agent_id": agent_id, "_limit": limit, "_offset": offset},
        ).execute()
        return res.data or []

    @classmethod
    async def is_paused(cls, agent_id: str, user_phone: str) -> bool:
        db = await get_client()
        res = await (
            db.table("agent_pauses")
            .select("paused_until")
            .eq("agent_id", agent_id)
            .eq("user_phone", user_phone)
            .gt("paused_until", datetime.now(timezone.utc).isoformat())
            .limit(1)
            .execute()
        )
        return bool(res and res.data)

    @classmethod
    async def pause(cls, agent_id: str, user_phone: str, minutes: int = 10) -> None:
        db = await get_client()
        until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
        await (
            db.table("agent_pauses")
            .upsert({"agent_id": agent_id, "user_phone": user_phone, "paused_until": until})
            .execute()
        )

    @classmethod
    async def resume(cls, agent_id: str, user_phone: str) -> None:
        db = await get_client()
        await (
            db.table("agent_pauses")
            .delete()
            .eq("agent_id", agent_id)
            .eq("user_phone", user_phone)
            .execute()
        )
