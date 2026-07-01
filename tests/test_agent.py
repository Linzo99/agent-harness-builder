"""Tests for the agent layer."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.context import AgentContext
from app.services.wasm.client import build_wasm_tools
from app.services.database import MessageService
from app.types.agent import AgentDeps
from app.services.channels.whatsapp.utils.client import WhatsappClient
from app.services.wasm.host import WasmHost

WASM_PATH = str(Path(__file__).parent / "fixtures" / "tools.wasm")


@pytest.fixture
def ctx(tmp_path):
    return AgentContext(
        agent_id="cust_1",
        auth_user_id="cl_1",
        system_prompt="Be helpful.",
        wasm_path=WASM_PATH,
        workspace_path=str(tmp_path),
        conversation_history=[],
        sender="+9991234567",
    )


async def test_wasm_tools_loaded_from_json(ctx):
    host = WasmHost(wasm_path=ctx.wasm_path, workspace_path=ctx.workspace_path)
    tools = build_wasm_tools(host)
    names = [t.name for t in tools]
    assert "write_file" in names
    assert "save_note" in names
    assert "get_notes" in names


async def test_wasm_tool_prepare_returns_correct_schema(ctx):
    from pydantic_ai.tools import ToolDefinition

    host = WasmHost(wasm_path=ctx.wasm_path, workspace_path=ctx.workspace_path)
    tools = build_wasm_tools(host)
    save_tool = next(t for t in tools if t.name == "save_note")

    fake_ctx = MagicMock()
    auto_def = ToolDefinition(name="save_note", description="", parameters_json_schema={})
    tool_def = await save_tool.prepare(fake_ctx, auto_def)

    assert tool_def.name == "save_note"
    assert "note" in tool_def.parameters_json_schema.get("properties", {})


async def test_wasm_tool_callable(ctx):
    host = WasmHost(wasm_path=ctx.wasm_path, workspace_path=ctx.workspace_path)
    tools = build_wasm_tools(host)
    save_tool = next(t for t in tools if t.name == "save_note")

    fake_ctx = MagicMock()
    fake_ctx.deps = AgentDeps(sender="+9991234567", agent_id="cust_1", account_ref="cl_1")

    result_json = await save_tool.function(fake_ctx, note="test note")
    result = json.loads(result_json)
    assert result["saved"] is True


async def test_run_agent_persists_messages(ctx, monkeypatch):
    fake_result = MagicMock()
    fake_result.output = "Hello! I'm here to help."

    save_mock = MagicMock()
    monkeypatch.setattr(MessageService, "save", save_mock)

    from app.services.channels.whatsapp.agent import WhatsappAgent
    with patch.object(WhatsappAgent.agent, "run", new_callable=AsyncMock, return_value=fake_result):
        response = await WhatsappAgent.run(ctx, "Hi there")

    assert response == "Hello! I'm here to help."
    assert save_mock.call_count == 2

    user_call = save_mock.call_args_list[0]
    assert user_call.args[2] == "user"
    assert user_call.args[3] == "Hi there"

    assistant_call = save_mock.call_args_list[1]
    assert assistant_call.args[2] == "assistant"
    assert assistant_call.args[3] == "Hello! I'm here to help."


async def test_client_send_text():
    with patch.object(WhatsappClient, "_post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = {}
        deps = AgentDeps(sender="+999", agent_id="cust_1", account_ref="cl_1")
        await WhatsappClient.send_text(deps, "Hello!")
        mock_post.assert_awaited_once()
        call_args = mock_post.call_args[0]
        assert call_args[0] == "messaging/send-text"
        assert call_args[1]["body"] == "Hello!"


async def test_client_send_buttons():
    from app.services.channels.whatsapp.types import Button, MessageBody

    with patch.object(WhatsappClient, "_post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = {}
        deps = AgentDeps(sender="+999", agent_id="cust_1", account_ref="cl_1")
        await WhatsappClient.send_buttons(
            deps,
            MessageBody(type="text", text="Pick one"),
            [Button(id="a", title="A")],
        )
        call_args = mock_post.call_args[0]
        assert call_args[0] == "messaging/send-buttons"
        assert call_args[1]["body"]["text"] == "Pick one"
