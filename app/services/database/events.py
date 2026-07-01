from __future__ import annotations

from app.utils.thread_helper import ThreadHelper

from ._client import get_client


class EventService:

    @classmethod
    @ThreadHelper.background
    async def log(cls, agent_id: str, event_type: str, payload: dict) -> None:
        try:
            db = await get_client()
            await db.table("agent_events").insert({
                "agent_id": agent_id,
                "type": event_type,
                "payload": payload,
            }).execute()
        except Exception:
            pass  # diagnostics must never break the agent run

    @classmethod
    async def recent(cls, agent_id: str, limit: int = 100) -> list[dict]:
        """Last N events, oldest first, flattened to {ts, type, **payload}."""
        db = await get_client()
        res = await (
            db.table("agent_events")
            .select("type, payload, ts")
            .eq("agent_id", agent_id)
            .order("ts", desc=True)
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )
        return [
            {"ts": r["ts"], "type": r["type"], **(r["payload"] or {})}
            for r in reversed(res.data or [])
        ]
