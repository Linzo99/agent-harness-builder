from __future__ import annotations

from app.context import AgentContext
from app.services.agent.channel.agent import BaseChannelAgent
from app.services.channels.base import ChannelMessage
from app.services.channels.whatsapp.channel import WhatsAppChannel
from app.utils.logger import get_logger

logger = get_logger(__name__)


class WhatsappAgent(BaseChannelAgent):

    @classmethod
    def get_instructions(cls, ctx: AgentContext) -> str:
        return (
            f"{ctx.system_prompt}"
            f"{WhatsAppChannel.get_instructions_suffix(ctx)}"
            f"{ctx.workflow_status}"
        )

    @classmethod
    def get_output_type(cls, ctx: AgentContext) -> object:
        return WhatsAppChannel.get_output_type(ctx)

    @classmethod
    def get_channel_tools(cls, ctx: AgentContext) -> list:
        return WhatsAppChannel.get_extra_tools(ctx)

    @classmethod
    async def process_message(cls, ctx: AgentContext, msg: ChannelMessage) -> None:
        from .utils.client import WhatsappClient
        # WaMCP routes replies by the sending WABA — carry it as the account_ref
        ctx.account_ref = msg.client_id
        with WhatsappClient.authorized(ctx.secrets.get("WAMCP_SECRET_KEY", "")):
            WhatsappClient.indicate_typing(msg.client_id, msg.message_id)
            await cls.run(ctx, msg.text)
