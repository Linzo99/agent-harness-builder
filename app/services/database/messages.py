from __future__ import annotations

from ._client import get_client
from app.utils.thread_helper import ThreadHelper


class MessageService:

    @classmethod
    async def get_recent(cls, agent_id: str, user_phone: str, limit: int) -> list[dict]:
        db = await get_client()
        res = await (
            db.table("agent_messages")
            .select("role, content")
            .eq("agent_id", agent_id)
            .eq("user_phone", user_phone)
            .order("created_at", desc=True)
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )
        return list(reversed(res.data or []))

    @classmethod
    async def get_conversation(
        cls, agent_id: str, user_phone: str, limit: int = 50, offset: int = 0, desc: bool = True
    ) -> list[dict]:
        """Paginated history for the admin conversations view."""
        db = await get_client()
        res = await (
            db.table("agent_messages")
            .select("role, content, created_at")
            .eq("agent_id", agent_id)
            .eq("user_phone", user_phone)
            .order("created_at", desc=desc)
            .order("id", desc=desc)
            .range(offset, offset + limit - 1)
            .execute()
        )
        return res.data or []

    @classmethod
    @ThreadHelper.background
    async def save(cls, agent_id: str, user_phone: str, role: str, content: str) -> None:
        db = await get_client()
        await db.table("agent_messages").insert({
            "agent_id":   agent_id,
            "user_phone": user_phone,
            "role":       role,
            "content":    content,
        }).execute()
