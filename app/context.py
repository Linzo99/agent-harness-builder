import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from cachetools import TTLCache

from app.services.database import AgentService, MessageService, ConversationService
from app.config import settings
from app.types.agent import AgentDeps


class AgentNotFound(Exception):
    pass


@dataclass
class AgentContext:
    agent_id: str
    auth_user_id: str          # the agent owner's Supabase auth id
    system_prompt: str
    workspace_path: str
    wasm_path: str | None
    sender: str = ""
    account_ref: str = ""      # channel account that sends (set by the channel, e.g. WABA client_id)
    is_paused: bool = False
    channel: str = "whatsapp"
    has_knowledge: bool = False
    model: str = ""            # "" = free platform model; else "<provider>:<name>"
    secrets: dict[str, str] = field(default_factory=dict)
    mcp_servers: list[dict] = field(default_factory=list)
    composio_connections: list[dict] = field(default_factory=list)
    conversation_history: list[dict] = field(default_factory=list)

    # Bounded TTL cache of loaded agent data — evicts by TTL and by LRU at maxsize.
    # One entry per business account; caps per-process memory.
    _cache: ClassVar[TTLCache[str, Any]] = TTLCache(
        maxsize=settings.agent_cache_max_size,
        ttl=settings.agent_cache_ttl,
    )

    def to_deps(self) -> AgentDeps:
        """Narrow tool-facing capability surface — deliberately omits secrets/history."""
        return AgentDeps(
            sender=self.sender,
            agent_id=self.agent_id,
            account_ref=self.account_ref,
            channel=self.channel,
        )

    @classmethod
    def invalidate_cache(cls, agent_id: str) -> None:
        """Drop cached agent data so the next build() reloads it (call after config edits)."""
        cls._cache.pop(agent_id, None)

    @classmethod
    async def build(
        cls,
        agent_id: str,
        sender: str,
        channel: str = "whatsapp",
        conversation_history: list[dict] | None = None,
    ) -> "AgentContext":
        agent, secrets, composio_connections, mcp_servers = await cls._get_agent_data(agent_id)
        if not agent:
            raise AgentNotFound(f"No active agent {agent_id!r}")
        # When history is supplied (e.g. a scheduled fire starts a fresh thread),
        # skip the get_recent query entirely.
        if conversation_history is None:
            history, paused = await asyncio.gather(
                MessageService.get_recent(agent["id"], sender, settings.history_limit),
                ConversationService.is_paused(agent["id"], sender),
            )
        else:
            history = conversation_history
            paused = await ConversationService.is_paused(agent["id"], sender)

        wasm_path, workspace_path = cls._paths(agent["id"])

        return cls(
            sender=sender,
            channel=channel,
            secrets=secrets,
            is_paused=paused,
            wasm_path=wasm_path,
            agent_id=agent["id"],
            mcp_servers=mcp_servers,
            conversation_history=history,
            workspace_path=workspace_path,
            auth_user_id=agent["auth_user_id"],
            system_prompt=agent["system_prompt"],
            composio_connections=composio_connections,
            has_knowledge=agent.get("has_knowledge", False),
            model=agent.get("model") or "",
        )

    @classmethod
    async def _get_agent_data(cls, agent_id: str) -> tuple[dict | None, dict, list, list]:
        cached = cls._cache.get(agent_id)
        if cached is not None:
            return cached
        data = await AgentService.get_with_data(agent_id)
        cls._cache[agent_id] = data
        return data

    @staticmethod
    def _paths(agent_id: str) -> tuple[str | None, str]:
        agent_dir = Path(settings.volumes_base_path) / agent_id
        wasm = agent_dir / "tools.wasm"
        return (str(wasm) if wasm.exists() else None, str(agent_dir / "workspace"))
