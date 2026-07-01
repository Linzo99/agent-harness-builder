from __future__ import annotations

from app.context import AgentContext
from app.services.agent.channel.agent import BaseChannelAgent
from app.services.channels.web.channel import WebChannel


class WebAgent(BaseChannelAgent):
    """Plain-text streaming agent for the web widget — only appends the web suffix."""

    @classmethod
    def get_instructions(cls, ctx: AgentContext) -> str:
        return f"{ctx.system_prompt}{WebChannel.get_instructions_suffix(ctx)}"
