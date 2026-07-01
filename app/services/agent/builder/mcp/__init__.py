"""MCP server exposing the agent-building tools to external harnesses.

Lets owners build their agents with their own tooling (Claude Code, Cursor,
any MCP client) instead of the in-app builder chat. Authentication is a
per-user API key (Authorization: Bearer agk_...); one connection can manage
all of the user's agents, so every agent-scoped tool takes an agent_id.

- server — the FastMCP instance and everything it exposes (tools, resources, prompts)
- utils  — auth, dynamic tool generation, skill loading
"""
from .server import mcp
