"""
composio_provider.py — AgenticProvider that outputs pydantic-ai Tool objects.

Fix: use Tool.from_schema() instead of Tool(..., parameters_json_schema=...)
Tool.__init__() does not accept parameters_json_schema as a kwarg — that field
lives on ToolDefinition. Tool.from_schema() is the correct classmethod for
building a Tool from an explicit JSON schema + a bare function.
"""

from typing import Any, Sequence

from composio.types import Tool as ComposioTool
from composio.core.provider import AgenticProvider, AgenticProviderExecuteFn

from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai.tools import Tool as PydanticTool


class PydanticAIProvider(AgenticProvider[PydanticTool, FunctionToolset], name="pydantic-ai"):
    """
    Composio provider that produces a pydantic-ai FunctionToolset.

    Each Composio tool becomes a pydantic-ai Tool whose function
    delegates back to Composio's execute_tool for auth-aware execution.
    """

    def wrap_tool(
        self,
        tool: ComposioTool,
        execute_tool: AgenticProviderExecuteFn,
    ) -> PydanticTool:

        # Capture slug in closure correctly
        def make_tool_fn(s: str):
            def tool_fn(**kwargs: Any) -> Any:
                result = execute_tool(s, kwargs)
                if not result.get("successful", False):
                    raise RuntimeError(
                        f"Tool {s} failed: {result.get('error', 'unknown error')}"
                    )
                return result.get("data", result)
            return tool_fn

        return PydanticTool.from_schema(
            name=tool.slug,
            function=make_tool_fn(tool.slug),
            description=tool.description or "",
            json_schema=tool.input_parameters,
            takes_ctx=False,  # no RunContext needed — Composio handles auth
        )

    def wrap_tools(
        self,
        tools: Sequence[ComposioTool],
        execute_tool: AgenticProviderExecuteFn,
    ) -> FunctionToolset:
        pydantic_tools = [self.wrap_tool(t, execute_tool) for t in tools]
        return FunctionToolset(tools=pydantic_tools)
