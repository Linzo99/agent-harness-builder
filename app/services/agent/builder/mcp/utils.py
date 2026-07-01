"""Helpers for the MCP server: auth, tool generation, and skill loading."""
from __future__ import annotations

import asyncio
import inspect
import typing
from types import SimpleNamespace

from cachetools import TTLCache
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic_ai.toolsets import FunctionToolset

from app.services.agent.builder.agent import SKILLS_DIR, BuilderAgent
from app.services.agent.builder.tools import BuilderDeps
from app.utils.agent.build import ensure_crate
from app.utils.agent.log import log_event

# State-changing tools whose calls land in the agent's event feed
_LOGGED_ACTIONS = {"build", "rollback", "checkout"}
# token -> auth_user_id; short TTL so revoked keys die quickly
_key_cache: TTLCache[str, str] = TTLCache(maxsize=500, ttl=60)
# agent_id -> session toolset; building a session is a network round-trip,
# so reuse it briefly across composio calls
_composio_cache: TTLCache[str, FunctionToolset] = TTLCache(maxsize=64, ttl=120)


# ── auth ──────────────────────────────────────────────────────────────────────

async def require_user() -> str:
    from fastmcp.server.dependencies import get_http_headers

    # include_all: fastmcp redacts the authorization header by default
    auth = get_http_headers(include_all=True).get("authorization", "")
    token = auth.removeprefix("Bearer ").strip()
    if not token:
        raise ToolError("Missing API key — send 'Authorization: Bearer agk_...'")

    cached = _key_cache.get(token)
    if cached:
        return cached

    from app.services.database import ApiKeyService

    user_id = await ApiKeyService.resolve(token)
    if not user_id:
        raise ToolError("Invalid API key")
    _key_cache[token] = user_id
    return user_id


async def require_agent(agent_id: str) -> dict:
    from app.services.database import AgentService

    user_id = await require_user()
    agent = await AgentService.get_by_id_for_owner(agent_id, user_id)
    if not agent:
        raise ToolError(f"No agent {agent_id!r} for this API key — call list_agents")
    return agent


# ── dynamic tool generation ───────────────────────────────────────────────────

async def builder_ctx(agent_id: str) -> SimpleNamespace:
    """A RunContext stand-in carrying the deps the builder tool functions use."""
    crate = await ensure_crate(agent_id)
    deps = BuilderDeps(
        agent_id=agent_id,
        auth_user_id="",  # unused by the tool functions
        backend=BuilderAgent.get_backend(crate),
    )
    return SimpleNamespace(deps=deps)


def register_tool(mcp: FastMCP, name: str, fn, description: str) -> None:
    """Expose a pydantic-ai tool function as an MCP tool.

    The wrapper drops the RunContext parameter, prepends agent_id, and keeps
    the original parameter names, types, and defaults so the MCP schema
    matches the in-app tool exactly.
    """
    hints = typing.get_type_hints(fn)
    params = [
        p.replace(annotation=hints.get(p.name, str))
        for p in list(inspect.signature(fn).parameters.values())[1:]  # drop ctx
    ]
    agent_param = inspect.Parameter(
        "agent_id", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=str
    )

    async def wrapper(agent_id: str, **kwargs):
        await require_agent(agent_id)
        if name in _LOGGED_ACTIONS:
            log_event(agent_id, "builder_action", action=name, source="mcp",
                      **{k: v for k, v in kwargs.items()
                         if isinstance(v, (str, int, bool)) and v != ""})
        result = await fn(await builder_ctx(agent_id), **kwargs)
        return result if isinstance(result, str) else str(result)

    wrapper.__name__ = name
    wrapper.__signature__ = inspect.Signature([agent_param, *params], return_annotation=str)
    wrapper.__annotations__ = {"agent_id": str, **{p.name: p.annotation for p in params}, "return": str}

    mcp.tool(wrapper, name=name, description=description)


def register_toolset(mcp: FastMCP, toolset: FunctionToolset, *, note: str = "") -> None:
    for name, tool in toolset.tools.items():
        description = (tool.description or "").strip() + note
        register_tool(mcp, name, tool.function, description)


# ── composio ──────────────────────────────────────────────────────────────────

async def get_composio_session(agent_id: str) -> FunctionToolset:
    """The agent's Composio session toolset — cached briefly."""
    cached = _composio_cache.get(agent_id)
    if cached:
        return cached

    cap = await BuilderAgent._get_composio_capability(agent_id)
    toolset = await asyncio.to_thread(cap.get_toolset)
    _composio_cache[agent_id] = toolset
    return toolset


# ── skills ────────────────────────────────────────────────────────────────────

def skill_body(filename: str) -> str:
    _, _, body = (SKILLS_DIR / filename).read_text().split("---", 2)
    return body.strip()
