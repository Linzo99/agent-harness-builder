"""Scheduled-message firing and creation.

Firing is driven externally: Supabase pg_cron selects due jobs and POSTs them to
/api/v1/scheduler/run, which calls Scheduler.fire_job(). The backend never queries
or mutates agent_scheduled_messages on the firing path — Supabase deletes one-offs as it
dispatches them (DELETE … RETURNING) and owns recurring jobs as native pg_cron
entries. This service only *creates* one-off rows (from Wasm tools) and *runs* the
agent for a job handed to it.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import ClassVar

from app.services.database import ScheduledMessageService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class Scheduler:

    _main_loop: ClassVar[asyncio.AbstractEventLoop | None] = None

    @classmethod
    def set_main_loop(cls, loop: asyncio.AbstractEventLoop) -> None:
        cls._main_loop = loop

    @classmethod
    async def fire_job(
        cls,
        agent_id: str,
        user_phone: str,
        message: str,
        channel: str = "whatsapp",
    ) -> None:
        """Run the agent for one scheduled job and deliver the reply on its channel.

        Pure executor — no DB reads or writes. Supabase has already removed/advanced
        the row by the time this runs (at-most-once).
        """
        from app.context import AgentContext, AgentNotFound
        from app.services.channels.registry import get as get_channel

        ch = get_channel(channel)
        if ch is None:
            logger.warning("scheduler_unknown_channel", channel=channel, agent_id=agent_id)
            return

        try:
            ctx = await AgentContext.build(agent_id, user_phone, channel=channel, conversation_history=[])
            await ch.fire_scheduled(ctx, message)
            logger.info("scheduler_fired", agent_id=agent_id, channel=channel)
        except AgentNotFound:
            logger.warning("scheduler_agent_not_found", agent_id=agent_id)
        except Exception as exc:
            logger.error("scheduler_fire_failed", agent_id=agent_id, error=str(exc))

    @classmethod
    def schedule_message(
        cls,
        agent_id: str,
        user_phone: str,
        message: str,
        *,
        channel: str = "whatsapp",
        delay_minutes: int | None = None,
    ) -> str:
        """Insert a one-shot scheduled message synchronously (called from a Wasm host
        thread). Recurring schedules are admin-only native pg_cron jobs, not rows."""
        if delay_minutes is None:
            raise ValueError("delay_minutes is required")

        fmt = "%Y-%m-%dT%H:%M:%SZ"
        next_run = (datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)).strftime(fmt)

        async def _insert() -> str:
            return await ScheduledMessageService.insert(
                agent_id=agent_id,
                user_phone=user_phone,
                message=message,
                trigger="at",
                schedule=next_run,
                next_run=next_run,
                channel=channel,
            )

        loop = cls._main_loop
        if loop is None or not loop.is_running():
            raise RuntimeError("scheduler main loop not initialized — was set_main_loop() called at startup?")
        return asyncio.run_coroutine_threadsafe(_insert(), loop).result(timeout=10)
