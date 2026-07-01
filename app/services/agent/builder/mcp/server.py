"""The MCP server: instance plus everything it exposes.

Tools are generated dynamically from BuilderAgent.get_toolsets(): each
pydantic-ai tool becomes an MCP tool with an agent_id parameter prepended
and ownership checked per call. Adding a tool to the builder automatically
exposes it here — descriptions, signatures, sandboxing, and safety
semantics (staging deploys, confirmed rollbacks) all come from the single
shared implementation.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastmcp import FastMCP

from app.config import settings
from app.services.agent.builder.agent import SKILLS_DIR, BuilderAgent

from .utils import get_composio_session, register_toolset, require_agent, require_user, skill_body

mcp = FastMCP(
    "agent-builder",
    instructions=(
        "Build and manage AI agents on the platform. The agent's source lives "
        "on the platform, NOT on your local machine — use this server's file "
        "tools (read_file, write_file, edit_file, glob, grep, ls), not local "
        "file access. Start with list_agents, read the build-guide prompt and "
        "the platform://sdk resource before writing tool code. A plain build() "
        "stages for testing; only build(commit_message=...) ships live."
    ),
)


# ── tools (dynamic) ───────────────────────────────────────────────────────────

_TOOLSET_NOTES = {
    "console": " Files live in the agent's workspace on the platform, not your local machine.",
}

for _ts in BuilderAgent.get_toolsets():
    register_toolset(mcp, _ts, note=_TOOLSET_NOTES.get(_ts.id or "", ""))


@mcp.tool
async def list_agents() -> str:
    """List the agents this API key can manage. Returns id, name, and whether
    the agent is live. Use the id as agent_id for every other tool."""
    from app.services.database._client import get_client

    user_id = await require_user()
    db = await get_client()
    res = await (
        db.table("agents")
        .select("id, name, is_active")
        .eq("auth_user_id", user_id)
        .order("created_at")
        .execute()
    )
    return json.dumps(res.data or [])


# ── composio bridge ───────────────────────────────────────────────────────────
@mcp.tool
async def composio(agent_id: str, tool_name: str | None = None, arguments: dict | None = None) -> str:
    """
    The agent's connected integrations (Gmail, Stripe, ... plus connection management).
    No tool_name: list available tools.
    tool_name only: that tool's parameter schema.
    tool_name + arguments: execute it (use {} for tools without parameters).
    """
    import asyncio

    from app.utils.agent.log import log_event

    await require_agent(agent_id)
    toolset = await get_composio_session(agent_id)

    if tool_name is None:
        return json.dumps([
            {"name": name, "description": (tool.description or "").strip()[:200]}
            for name, tool in toolset.tools.items()
        ])

    tool = toolset.tools.get(tool_name)
    if not tool:
        raise ToolError(f"Unknown Composio tool {tool_name!r} — call composio(agent_id) to list")

    if arguments is None:
        return json.dumps({
            "name": tool_name,
            "description": (tool.description or "").strip(),
            "parameters": tool.function_schema.json_schema,
        })

    log_event(agent_id, "builder_action", action="composio", source="mcp", tool=tool_name)
    result = await asyncio.to_thread(lambda: tool.function(**arguments))
    return result if isinstance(result, str) else json.dumps(result, default=str)


# ── resources ─────────────────────────────────────────────────────────────────

@mcp.resource("platform://sdk", description="The Rust SDK source your tool code compiles against (read-only). Use ONLY what it exports.")
async def sdk_source() -> str:
    await require_user()
    return Path(settings.sdk_path).read_text()


@mcp.resource("agent://{agent_id}/tools.json", description="The agent's customer-facing tool catalog.")
async def tools_json(agent_id: str) -> str:
    await require_agent(agent_id)
    path = Path(settings.volumes_base_path) / agent_id / "data" / "tools.json"
    return path.read_text() if path.exists() else '{"tools": []}'


@mcp.resource("agent://{agent_id}/webhooks.yaml", description="The agent's inbound webhook configuration.")
async def webhooks_yaml(agent_id: str) -> str:
    await require_agent(agent_id)
    path = Path(settings.volumes_base_path) / agent_id / "data" / "webhooks.yaml"
    return path.read_text() if path.exists() else "# no webhooks configured"


@mcp.resource("agent://{agent_id}/mcp-servers", description="MCP servers configured on this agent (no secrets). Connect to them directly from your own client.")
async def agent_mcp_servers(agent_id: str) -> str:
    from app.services.database import McpServerService

    await require_agent(agent_id)
    servers = await McpServerService.list(agent_id)
    safe = [
        {k: s.get(k) for k in ("name", "description", "url", "is_active")}
        for s in servers
    ]
    return json.dumps(safe)


# ── prompts ───────────────────────────────────────────────────────────────────

@mcp.prompt(name="build-guide", description="How to build, test, and ship a capability on this platform. Read before writing any tool code.")
def build_guide() -> str:
    text = (SKILLS_DIR / "instructions.md").read_text()
    # The BUILD GUIDE block, without the in-app persona rules or inline SDK
    # (the SDK is the platform://sdk resource).
    start = text.find("# Building a customer tool")
    end = text.find("═", start)
    guide = text[start:end].strip() if start != -1 and end != -1 else text
    return guide + "\n\nThe SDK source is available as the platform://sdk resource."


@mcp.prompt(name="setup-webhook", description="How to connect an external service (Stripe, Calendly, ...) via inbound webhooks.")
def setup_webhook() -> str:
    return skill_body("setup-webhook.md")


@mcp.prompt(name="build-workflow", description="How to design and write a conversational workflow file.")
def build_workflow() -> str:
    return skill_body("build-workflow.md")
