"""Tests for message routing."""
from unittest.mock import AsyncMock

import pytest

from app.context import AgentContext, AgentNotFound
from app.services.database import (
    AgentService, ConversationService, MessageService, WorkflowStateService,
)

AGENT = {
    "id": "agent-uuid-001",
    "auth_user_id": "client_001",
    "whatsapp_number": "+1234567890",
    "name": "Test Biz",
    "system_prompt": "You are a helpful assistant.",
    "is_active": True,
}
SECRETS = {"API_KEY": "sk_live_42"}


@pytest.fixture(autouse=True)
def _stub_workflow_state(monkeypatch):
    """AgentContext.build reads workflow state; no active flow by default in these tests."""
    monkeypatch.setattr(WorkflowStateService, "get", AsyncMock(return_value=None))


@pytest.fixture
def mock_services(monkeypatch):
    monkeypatch.setattr(AgentService, "get_with_data",
                        AsyncMock(return_value=(AGENT, {}, [], [])))
    monkeypatch.setattr(MessageService, "get_recent", AsyncMock(return_value=[]))
    monkeypatch.setattr(ConversationService, "is_paused", AsyncMock(return_value=False))


async def test_known_client_returns_context(mock_services):
    ctx = await AgentContext.build("agent-uuid-001", "+9991234567")
    assert ctx.agent_id == AGENT["id"]
    assert ctx.auth_user_id == "client_001"
    assert ctx.sender == "+9991234567"
    assert "helpful assistant" in ctx.system_prompt
    assert ctx.wasm_path is None


async def test_unknown_client_raises(monkeypatch):
    monkeypatch.setattr(AgentService, "get_with_data",
                        AsyncMock(return_value=(None, {}, [], [])))
    with pytest.raises(AgentNotFound):
        await AgentContext.build("no-such-agent", "+9991234567")


async def test_history_passed_into_context(monkeypatch):
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}]
    monkeypatch.setattr(AgentService, "get_with_data",
                        AsyncMock(return_value=(AGENT, {}, [], [])))
    monkeypatch.setattr(MessageService, "get_recent", AsyncMock(return_value=history))
    monkeypatch.setattr(ConversationService, "is_paused", AsyncMock(return_value=False))

    ctx = await AgentContext.build("agent-uuid-001", "+333333")
    assert len(ctx.conversation_history) == 2
    assert ctx.conversation_history[0]["role"] == "user"
    assert ctx.conversation_history[1]["role"] == "assistant"


async def test_secrets_loaded_into_context(monkeypatch):
    monkeypatch.setattr(AgentService, "get_with_data",
                        AsyncMock(return_value=(AGENT, SECRETS, [], [])))
    monkeypatch.setattr(MessageService, "get_recent", AsyncMock(return_value=[]))
    monkeypatch.setattr(ConversationService, "is_paused", AsyncMock(return_value=False))

    ctx = await AgentContext.build("agent-uuid-001", "+444444")
    assert ctx.secrets == SECRETS


async def test_no_secrets_is_empty_dict(mock_services):
    ctx = await AgentContext.build("agent-uuid-001", "+555555")
    assert ctx.secrets == {}


async def test_paused_flag_propagated(monkeypatch):
    monkeypatch.setattr(AgentService, "get_with_data",
                        AsyncMock(return_value=(AGENT, {}, [], [])))
    monkeypatch.setattr(MessageService, "get_recent", AsyncMock(return_value=[]))
    monkeypatch.setattr(ConversationService, "is_paused", AsyncMock(return_value=True))

    ctx = await AgentContext.build("agent-uuid-001", "+666666")
    assert ctx.is_paused is True
