from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from pydantic_ai import Agent
from pydantic_ai.capabilities import MCP
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart,
)
from pydantic_ai.toolsets import FunctionToolset

from app.config import settings
from app.context import AgentContext
from app.types.agent import AgentDeps
from app.services.channels.base import ChannelMessage
from app.services.database import MessageService
from app.services.wasm.client import build_wasm_tools
from app.services.wasm.host import WasmHost
from app.services.wasm.config import WasiSandboxConfig
from app.services.agent.channel.tools import (
    clear_workflow_status, search_knowledge, set_workflow_status,
)
from app.services.agent.model import MODEL_API_KEY, resolve_model
from app.utils.agent.log import log_hook
from app.utils.agent.helpers import resolve_mcp_headers
from app.utils.logger import get_logger
from app.utils.agent.skills import load_workflows

logger = get_logger(__name__)



_agent: Agent[AgentDeps] = Agent(
    settings.default_model,
    deps_type=AgentDeps,
    retries=3,
    capabilities=[log_hook],
)


class BaseChannelAgent:

    agent: ClassVar[Agent[AgentDeps]] = _agent

    @classmethod
    def get_instructions(cls, ctx: AgentContext) -> str:
        return f"{ctx.system_prompt}{ctx.workflow_status}"

    @classmethod
    def get_output_type(cls, ctx: AgentContext) -> object:  # noqa: ARG003
        return str

    @classmethod
    def get_base_tools(cls, ctx: AgentContext) -> list:
        tools = [set_workflow_status, clear_workflow_status]
        if ctx.has_knowledge:
            tools.append(search_knowledge)
        return tools

    @classmethod
    def get_capabilities(cls, ctx: AgentContext) -> list:
        caps = list(load_workflows(ctx.agent_id, settings.volumes_base_path))
        if ctx.composio_connections:
            from app.utils.agent.composio.capability import AgentDeps as ComposioAgentDeps, ComposioCapability
            composio_deps = ComposioAgentDeps(agent_id=ctx.agent_id, composio_connections=ctx.composio_connections)
            caps.append(ComposioCapability.for_user(composio_deps))
        for server in ctx.mcp_servers:
            caps.append(MCP(
                url=server["url"],
                id=server["name"].lower().replace("_", "-"),
                description=server.get("description"),
                headers=resolve_mcp_headers(server, ctx.secrets) or None,
                native=True
            ))
        return caps

    @classmethod
    def get_channel_tools(cls, ctx: AgentContext) -> list:
        return []

    @classmethod
    async def process_message(cls, ctx: AgentContext, msg: ChannelMessage) -> str | None:
        return await cls.run(ctx, msg.text)

    @classmethod
    async def run(cls, ctx: AgentContext, user_text: str) -> str:
        MessageService.save(ctx.agent_id, ctx.sender, "user", user_text)

        deps = ctx.to_deps()

        base_tools = cls.get_base_tools(ctx)
        capabilities = cls.get_capabilities(ctx)
        channel_tools = cls.get_channel_tools(ctx)
        # wasm generated tools
        wasm_tools = cls._build_wasm_tools(ctx)

        model = resolve_model(ctx.model, ctx.secrets.get(MODEL_API_KEY, ""))

        try:
            result = await cls.agent.run(
                user_text,
                model=model,
                deps=deps,
                output_type=cls.get_output_type(ctx),
                instructions=cls.get_instructions(ctx),
                message_history=cls.build_history(ctx.conversation_history),
                capabilities=capabilities or None,  # type: ignore[arg-type]
                toolsets=[FunctionToolset([*base_tools, *wasm_tools, *channel_tools])],
            )
        except UnexpectedModelBehavior as exc:
            # Output retries exhausted (e.g. every send attempt failed). Not a bug —
            # log concisely (no traceback) and give up on this message.
            logger.error(
                "agent_output_error",
                agent_id=ctx.agent_id,
                channel=ctx.channel,
                error=str(exc),
            )
            return ""

        response = str(result.output)

        MessageService.save(ctx.agent_id, ctx.sender, "assistant", response)
        return response

    @classmethod
    def build_history(cls, records: list[dict]) -> list[ModelMessage]:
        role_map = {
            "user": lambda c: ModelRequest(parts=[UserPromptPart(content=c)]),
            "assistant": lambda c: ModelResponse(parts=[TextPart(content=c)]),
        }
        return [
            role_map[role](msg["content"])
            for msg in records
            if (role := msg.get("role")) in role_map
        ]

    @classmethod
    def _build_wasm_tools(cls, ctx: AgentContext) -> list:
        if not ctx.wasm_path:
            return []
        workspace = str(Path(ctx.workspace_path).resolve())
        env_vars = {**ctx.secrets, "USER_ID": ctx.sender}
        sandbox = WasiSandboxConfig(workspace_path=workspace, env_vars=env_vars)
        host = WasmHost(
            wasm_path=str(Path(ctx.wasm_path).resolve()),
            workspace_path=workspace,
            agent_id=ctx.agent_id,
            user_phone=ctx.sender,
            channel=ctx.channel,
            sandbox=sandbox,
        )
        return build_wasm_tools(host)

