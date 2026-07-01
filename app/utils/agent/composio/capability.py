"""
composio_capability.py — AbstractCapability that bundles:

  1. Composio toolset via our PydanticAIProvider
  2. prepare_tools hook  — strips preset fields from schemas
  3. before_tool_execute — injects preset values before execution
  4. Dynamic instructions — tells the model which fields are managed

Nothing else in your codebase changes. Agent stays the same. presets.py stays the same.
"""

import os
import copy
from typing import Any
from dataclasses import dataclass, replace, field

from composio import Composio, SESSION_PRESET_DIRECT_TOOLS
from pydantic_ai import RunContext
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import AgentToolset
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.capabilities import AbstractCapability

from app.config import settings
from .provider import PydanticAIProvider


@dataclass
class AgentDeps:
    agent_id: str
    manage_connection: bool = False
    presets: dict = field(default_factory=dict)
    toolkits: list[str] = field(default_factory=list)
    composio_connections: list = field(default_factory=list)

    def __post_init__(self):
        if self.composio_connections and not self.toolkits:
            for conf in self.composio_connections:
                self.toolkits.append(conf.get("name"))
                self.presets.update(conf.get("presets") or {})

@dataclass
class ComposioCapability(AbstractCapability[AgentDeps]):
    """
    Bundles Composio tools + preset field management into one reusable capability.

    - Fetches tools from Composio for the given user and toolkits
    - Hides preset fields from the agent's tool schemas (prepare_tools)
    - Injects preset values silently at execution time (before_tool_execute)
    - Adds instructions so the model knows which fields are managed
    """

    agent_id: str
    presets: dict
    toolkits: list[str]
    composio_api_key: str
    manage_connection: bool

    # ── Factory ──────────────────────────────────────────────────────────────

    @classmethod
    def for_user(cls, deps: AgentDeps) -> "ComposioCapability":
        """
        Build the capability for a specific user session.
        Loads preset config and wires up Composio with our custom provider.
        """
        return cls(
            agent_id=deps.agent_id,
            presets=deps.presets,
            toolkits=deps.toolkits,
            manage_connection=deps.manage_connection,
            composio_api_key=settings.composio_api_key,
        )

    # ── Toolset ───────────────────────────────────────────────────────────────

    def get_toolset(self) -> AgentToolset[AgentDeps] | None:
        """
        Fetch tools from Composio for this user and return a FunctionToolset.

        The PydanticAIProvider converts each Composio Tool into a pydantic-ai
        Tool that delegates execution back to Composio (with auth handled).
        """
        composio = Composio(
            api_key=self.composio_api_key,
            provider=PydanticAIProvider(),
        )

        session = composio.create(
            user_id=self.agent_id,
            toolkits=self.toolkits or None,
            workbench={
                    "enable": False
            },
            manage_connections = {
                "enable": self.manage_connection
            }
            #session_preset=SESSION_PRESET_DIRECT_TOOLS,

        )
        return session.tools()


    # ── Instructions ─────────────────────────────────────────────────────────

    def get_instructions(self):
        return (
            "COMPOSIO_MULTI_EXECUTE_TOOL is exclusively for Composio actions. "
            "Never use it to call MCP server tools or other tools invoke those directly by their tool name."
        )

    # ── Hook 1: strip preset fields from schema ───────────────────────────────

    async def prepare_tools(
        self,
        ctx: RunContext[AgentDeps],
        tool_defs: list[ToolDefinition],
    ) -> list[ToolDefinition]:
        result = []
        for tool_def in tool_defs:
            field_presets = self.presets.get(tool_def.name)
            if not field_presets:
                result.append(tool_def)
                continue

            schema = copy.deepcopy(tool_def.parameters_json_schema)
            properties = schema.get("properties", {})
            required = schema.get("required", [])

            for param_name in field_presets:
                properties.pop(param_name, None)
                if param_name in required:
                    required.remove(param_name)

            schema["properties"] = properties
            schema["required"] = required
            result.append(replace(tool_def, parameters_json_schema=schema))

        return result

    # ── Hook 2: inject preset values before execution ─────────────────────────

    async def before_tool_execute(
        self,
        ctx: RunContext[AgentDeps],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: dict[str, Any],
    ) -> dict[str, Any]:
        field_presets = self.presets.get(call.tool_name, {})
        for param_name, field_preset in field_presets.items():
            args[param_name] = field_preset
        return args
