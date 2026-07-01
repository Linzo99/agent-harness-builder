"""Per-(agent, channel) outbound routing handle.

Maps an agent to the provider account that sends on a given channel — e.g. the
WhatsApp WABA `client_id`. Populated opportunistically from inbound webhooks
(every inbound event already carries the account id), so a scheduled fire — which
has no inbound event — can still resolve who to send as.
"""
from __future__ import annotations

from app.services.database._client import _one, get_client
from app.utils.logger import get_logger
from app.utils.thread_helper import ThreadHelper

logger = get_logger(__name__)


class ChannelConnectionService:

    @classmethod
    async def get(cls, agent_id: str, channel: str) -> str | None:
        db = await get_client()
        res = await (
            db.table("channel_connections")
            .select("account_ref")
            .eq("agent_id", agent_id)
            .eq("channel", channel)
            .limit(1)
            .execute()
        )
        row = _one(res)
        return row["account_ref"] if row else None

    @classmethod
    @ThreadHelper.background
    async def upsert(cls, agent_id: str, channel: str, account_ref: str) -> None:
        db = await get_client()
        await (
            db.table("channel_connections")
            .upsert(
                {"agent_id": agent_id, "channel": channel, "account_ref": account_ref},
                on_conflict="agent_id,channel",
            )
            .execute()
        )
