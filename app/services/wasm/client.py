"""Builds PydanticAI Tool objects from tools.json + WasmHost.

Moved from app/agent/mcp_client.py — same logic, new home.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cachetools import LRUCache
from pydantic_ai import RunContext
from pydantic_ai.tools import Tool, ToolDefinition

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

# tools.json path → (mtime, parsed tool list)
_tools_json_cache: LRUCache[str, tuple[float, list[dict]]] = LRUCache(
    maxsize=settings.tools_json_cache_max_size
)


def _load_tools_json(wasm_path: str) -> list[dict]:
    tools_json = Path(wasm_path).parent / "tools.json"
    if not tools_json.exists():
        logger.warning("tools_json_not_found", path=str(tools_json))
        return []
    key = str(tools_json)
    mtime = tools_json.stat().st_mtime
    cached = _tools_json_cache.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    data = json.loads(tools_json.read_text())
    tools = data.get("tools", [])
    _tools_json_cache[key] = (mtime, tools)
    return tools


def _make_wasm_tool(host, tool_def: dict) -> Tool:
    tool_name = tool_def["name"]
    tool_description = tool_def.get("description", "")
    tool_schema = tool_def.get("parameters", {"type": "object", "properties": {}})

    async def _handler(ctx: RunContext[Any], **kwargs: Any) -> str:
        result = await host.call_tool(tool_name, kwargs)
        if result.get("success"):
            return json.dumps(result["result"])
        return f"Error: {result.get('error', 'unknown error')}"

    async def _prepare(ctx: RunContext[Any], _auto: ToolDefinition) -> ToolDefinition:
        return ToolDefinition(
            name=tool_name,
            description=tool_description,
            parameters_json_schema=tool_schema,
        )

    _handler.__name__ = tool_name
    _handler.__doc__ = tool_description
    return Tool(_handler, takes_ctx=True, prepare=_prepare)


def build_wasm_tools(host) -> list[Tool]:
    tool_defs = _load_tools_json(host.wasm_path)
    tools = [_make_wasm_tool(host, td) for td in tool_defs]
    logger.debug("wasm_tools_loaded", count=len(tools), path=host.wasm_path)
    return tools
