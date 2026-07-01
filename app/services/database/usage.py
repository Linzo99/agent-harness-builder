from __future__ import annotations

from app.utils.thread_helper import ThreadHelper

from ._client import get_client


class UsageService:

    @classmethod
    @ThreadHelper.background
    async def record(
        cls,
        agent_id: str,
        *,
        user_id: str = "",
        channel: str = "whatsapp",
        model: str | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_read_tokens: int = 0,
        cache_write_tokens: int = 0,
        total_tokens: int = 0,
        requests: int = 0,
        tool_calls: int = 0,
    ) -> None:
        """Record one agent run's token usage. Fire-and-forget — never break a run."""
        try:
            db = await get_client()
            await db.table("agent_usage_events").insert({
                "agent_id": agent_id,
                "user_id": user_id or None,
                "channel": channel,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_read_tokens": cache_read_tokens,
                "cache_write_tokens": cache_write_tokens,
                "total_tokens": total_tokens,
                "requests": requests,
                "tool_calls": tool_calls,
            }).execute()
        except Exception:
            pass  # usage metering must never break the agent run

    @classmethod
    async def summary(cls, agent_id: str, days: int = 30) -> dict:
        """All-time totals plus a zero-filled per-day series for the last `days`
        days, in one DB call: {"totals": {...}, "daily": [{day, runs, tokens}]}."""
        db = await get_client()
        res = await db.rpc(
            "agent_usage_summary",
            {"_agent_id": agent_id, "_days": days},
        ).execute()
        return res.data or {"totals": {}, "daily": []}
