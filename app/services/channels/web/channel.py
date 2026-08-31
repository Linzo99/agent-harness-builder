"""Web chat channel — plain Markdown replies for a browser widget.

Inbound messages arrive on the shared channel webhook
``POST /api/v1/channels/web/{agent_id}`` (see `app/api/v1/channels.py`) as
``{"session_id": ..., "text": ...}``; `handle_event` runs the agent and the
endpoint returns the reply as ``{"status": "ok", "response": "..."}``.
"""
from __future__ import annotations

from typing import ClassVar

from app.context import AgentContext
from app.services.channels.base import BaseChannel
from app.utils.logger import get_logger

logger = get_logger(__name__)


class WebChannel(BaseChannel):
    name: ClassVar[str] = "web"

    @classmethod
    async def handle_event(cls, agent_id: str, event: dict) -> str | None:
        """Run the agent for ``{"session_id": ..., "text": ...}`` and return the reply."""
        session_id = event.get("session_id") or "web-guest"
        text = (event.get("text") or "").strip()
        if not text:
            return None

        ctx = await AgentContext.build(agent_id, session_id, channel=cls.name)
        if ctx.is_paused:
            return None

        from .agent import WebAgent
        return await WebAgent.run(ctx, text)

    @classmethod
    def get_output_type(cls, ctx: AgentContext) -> object:  # noqa: ARG003
        return str

    @classmethod
    async def fire_scheduled(cls, ctx: AgentContext, message: str) -> None:  # noqa: ARG003
        # Web is request/response only — there's no open socket to push to a visitor.
        logger.debug("web_fire_scheduled_noop", agent_id=ctx.agent_id)

    @classmethod
    def get_instructions_suffix(cls, ctx: AgentContext) -> str:  # noqa: ARG003
        return """
## Communication Style
- You are chatting in a web widget. Replies render as Markdown — use it (lists, **bold**, links).
- Keep answers focused and skimmable. ALWAYS respond in the language the user is using.

## Scope
Your knowledge and actions are limited to the tools and information provided.
Focus on what you CAN do. Never say "I can't" — redirect naturally.
You cannot create, modify, or delete tools."""
