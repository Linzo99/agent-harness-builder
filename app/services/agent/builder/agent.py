"""Builder agent — generates, compiles, tests, and deploys customer Wasm tools."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from pydantic_ai import Agent
from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai_backends.permissions import PERMISSIVE_RULESET
from pydantic_ai_backends import LocalBackend, create_console_toolset

from app.config import settings
from app.utils.agent.skills import load_skill
from app.services.agent.builder.tools import (
    BuilderDeps, build, checkout, get_prompt, get_recent_events,
    list_history, rollback, test_tool, update_prompt,
)

SKILLS_DIR = Path(__file__).parent / "skills"
INSTRUCTIONS_PATH = SKILLS_DIR / "instructions.md"

# Bare shared instance — instructions, toolsets, and capabilities are passed
# per run from the BuilderAgent classmethods below.
_agent: Agent[BuilderDeps] = Agent(
    settings.default_model,
    deps_type=BuilderDeps,
)


class BuilderAgent:

    agent: ClassVar[Agent[BuilderDeps]] = _agent

    @classmethod
    def get_backend(cls, agent_dir: Path | str) -> LocalBackend:
        """Filesystem backend scoped to one agent's crate — the sandbox boundary."""
        return LocalBackend(
            root_dir=str(agent_dir),
            allowed_directories=[str(agent_dir)],
            enable_execute=False,
            permissions=PERMISSIVE_RULESET,
        )

    @classmethod
    def get_instructions(cls, agent_id: str) -> str:
        sdk_src = Path(settings.sdk_path).read_text()
        webhook_base = f"{settings.public_base_url.rstrip('/')}/api/v1/webhook/{agent_id}"
        return (
            INSTRUCTIONS_PATH.read_text()
            .replace("{sdk_src}", sdk_src)
            .replace("{webhook_base}", webhook_base)
        )

    @classmethod
    def get_toolsets(cls) -> list[FunctionToolset]:
        """All builder toolsets: file tools + build/test/versioning tools.
        The ids let consumers (e.g. the MCP server) distinguish the groups."""
        return [
            create_console_toolset(
                include_execute=False,
                permissions=PERMISSIVE_RULESET,
                edit_format="str_replace",
                id="console",
            ),
            FunctionToolset(
                [build, test_tool, list_history, rollback, checkout,
                 get_recent_events, get_prompt, update_prompt],
                id="builder",
            ),
        ]

    @classmethod
    async def get_capabilities(cls, agent_id: str) -> list:
        """Per-session capabilities: on-demand skills, Composio (owner manages
        connections), and the agent's configured MCP servers."""
        from pydantic_ai.capabilities import MCP
        from app.services.database import AgentService
        from app.utils.agent.helpers import resolve_mcp_headers

        _, secrets, _, mcp_servers = await AgentService.get_with_data(agent_id)

        capabilities: list = [
            load_skill(SKILLS_DIR / "setup-webhook.md"),
            load_skill(SKILLS_DIR / "build-workflow.md"),
            await cls._get_composio_capability(agent_id),
        ]
        for server in mcp_servers:
            capabilities.append(MCP(
                url=server["url"],
                id=server["name"].lower().replace("_", "-"),
                description=server.get("description"),
                headers=resolve_mcp_headers(server, secrets) or None,
                defer_loading=True,
                native=True,
            ))
        return capabilities

    @classmethod
    async def _get_composio_capability(cls, agent_id: str):
        """Composio capability for this agent: session toolset + preset hooks.
        Used by get_capabilities; the MCP bridge calls it too for .get_toolset()."""
        from app.utils.agent.composio.capability import AgentDeps as ComposioAgentDeps, ComposioCapability

        return ComposioCapability.for_user(ComposioAgentDeps(
            agent_id=agent_id,
            manage_connection=True
        ))

    @classmethod
    async def get_model(cls, agent_id: str):
        """The agent's configured model — the same selection the channel agent runs on.

        Free/no key falls back to the platform default; a paid model uses the owner's
        stored key. So the builder chat runs on whatever model powers the agent itself.
        """
        from app.services.database import AgentService
        from app.services.agent.model import MODEL_API_KEY, resolve_model

        agent, secrets, _, _ = await AgentService.get_with_data(agent_id)
        return resolve_model((agent or {}).get("model"), secrets.get(MODEL_API_KEY, ""))

    @classmethod
    async def _prepare(cls, agent_id: str, auth_user_id: str) -> tuple[Path, BuilderDeps, list]:
        """Scaffold crate if needed, return (agent_dir, deps, capabilities)."""
        from app.utils.agent.build import ensure_crate

        agent_dir = await ensure_crate(agent_id)
        deps = BuilderDeps(
            agent_id=agent_id,
            auth_user_id=auth_user_id,
            backend=cls.get_backend(agent_dir),
        )
        return agent_dir, deps, await cls.get_capabilities(agent_id)
