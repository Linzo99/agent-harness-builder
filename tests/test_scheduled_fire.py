"""Tests for scheduled WhatsApp fires and channel-connection sender resolution."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.context import AgentContext
from app.services.database import ChannelConnectionService
from app.services.channels.whatsapp.channel import WhatsAppChannel


def _ctx() -> AgentContext:
    return AgentContext(
        agent_id="agent-1",
        auth_user_id="owner-1",
        system_prompt="Be helpful.",
        workspace_path="/tmp/ws",
        wasm_path=None,
        sender="+9991234567",
        channel="whatsapp",
    )


async def test_resolve_account_ref_delegates_to_connection_service():
    with patch.object(ChannelConnectionService, "get",
                      new_callable=AsyncMock, return_value="waba-123") as get:
        assert await WhatsAppChannel.resolve_account_ref("agent-1") == "waba-123"
        get.assert_awaited_once_with("agent-1", "whatsapp")


async def test_fire_scheduled_sets_account_ref_and_runs():
    ctx = _ctx()
    from app.services.channels.whatsapp.agent import WhatsappAgent
    with patch.object(ChannelConnectionService, "get",
                      new_callable=AsyncMock, return_value="waba-123"), \
         patch.object(WhatsappAgent, "run", new_callable=AsyncMock) as run:
        await WhatsAppChannel.fire_scheduled(ctx, "Your appointment is tomorrow")

    assert ctx.account_ref == "waba-123"
    run.assert_awaited_once()
    assert run.await_args.args[1] == "[SCHEDULED] Your appointment is tomorrow"


async def test_fire_scheduled_skips_when_no_connection():
    ctx = _ctx()
    from app.services.channels.whatsapp.agent import WhatsappAgent
    with patch.object(ChannelConnectionService, "get",
                      new_callable=AsyncMock, return_value=None), \
         patch.object(WhatsappAgent, "run", new_callable=AsyncMock) as run:
        await WhatsAppChannel.fire_scheduled(ctx, "noop")

    run.assert_not_awaited()
    assert ctx.account_ref == ""


async def test_web_channel_resolve_account_ref_is_none():
    from app.services.channels.web.channel import WebChannel
    assert await WebChannel.resolve_account_ref("agent-1") is None
