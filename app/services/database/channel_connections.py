"""Per-(agent, channel) outbound routing link.

Maps an agent to the provider account it sends as on a channel — e.g. the
WhatsApp WABA `client_id` (`clients.id` in WaMCP). Set explicitly by the owner
via settings, so a scheduled/proactive fire (which has no inbound event) can
resolve who to send as.
"""
from __future__ import annotations

from app.services.database._client import _one, get_client


class ChannelConnectionService:

    @classmethod
    async def get(cls, agent_id: str, channel: str) -> str | None:
        db = await get_client()
        res = await (
            db.table("agent_channel_connections")
            .select("account_ref")
            .eq("agent_id", agent_id)
            .eq("channel", channel)
            .limit(1)
            .execute()
        )
        row = _one(res)
        return row["account_ref"] if row else None

    @classmethod
    async def set(cls, agent_id: str, channel: str, account_ref: str) -> None:
        db = await get_client()
        await (
            db.table("agent_channel_connections")
            .upsert(
                {"agent_id": agent_id, "channel": channel, "account_ref": account_ref},
                on_conflict="agent_id,channel",
            )
            .execute()
        )

    @classmethod
    async def delete(cls, agent_id: str, channel: str) -> None:
        db = await get_client()
        await (
            db.table("agent_channel_connections")
            .delete()
            .eq("agent_id", agent_id)
            .eq("channel", channel)
            .execute()
        )
