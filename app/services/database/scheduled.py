from __future__ import annotations

from ._client import get_client


class ScheduledMessageService:
    """One-off scheduled messages. Rows are created here (from Wasm tools or the
    owner dashboard) and swept/deleted by Supabase pg_cron on dispatch.
    Recurring schedules are native pg_cron jobs, not rows."""

    @classmethod
    async def list_for_agent(cls, agent_id: str, limit: int = 100) -> list[dict]:
        """Upcoming scheduled messages for an agent, soonest first."""
        db = await get_client()
        res = await (
            db.table("agent_scheduled_messages")
            .select("id, user_phone, message, trigger, schedule, next_run, channel, created_at")
            .eq("agent_id", agent_id)
            .order("next_run")
            .limit(limit)
            .execute()
        )
        return res.data or []

    @classmethod
    async def delete_for_agent(cls, agent_id: str, msg_id: str) -> list[dict]:
        """Cancel a scheduled message owned by this agent. Returns the deleted rows."""
        db = await get_client()
        res = await (
            db.table("agent_scheduled_messages")
            .delete()
            .eq("agent_id", agent_id)
            .eq("id", msg_id)
            .execute()
        )
        return res.data or []

    @classmethod
    async def schedule_cron_job(
        cls, *, msg_id: str, agent_id: str, user_phone: str, message: str, channel: str, cron: str
    ) -> None:
        """Create the native pg_cron job that fires a recurring scheduled message."""
        db = await get_client()
        await db.rpc("agent_schedule_cron", {
            "p_id": msg_id,
            "p_agent_id": agent_id,
            "p_user_phone": user_phone,
            "p_message": message,
            "p_channel": channel,
            "p_cron": cron,
        }).execute()

    @classmethod
    async def unschedule_cron_job(cls, msg_id: str) -> None:
        """Drop the native pg_cron job for a recurring scheduled message."""
        db = await get_client()
        await db.rpc("agent_unschedule_cron", {"p_id": msg_id}).execute()

    @classmethod
    async def insert(
        cls,
        agent_id: str,
        user_phone: str,
        message: str,
        trigger: str,
        schedule: str,
        next_run: str,
        channel: str = "whatsapp",
    ) -> str:
        db = await get_client()
        res = await (
            db.table("agent_scheduled_messages")
            .insert({
                "agent_id":   agent_id,
                "user_phone": user_phone,
                "message":    message,
                "trigger":    trigger,
                "schedule":   schedule,
                "next_run":   next_run,
                "channel":    channel,
            })
            .execute()
        )
        return res.data[0]["id"]
