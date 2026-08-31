"""WhatsApp channel implementation."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime
from typing import ClassVar

from app.config import settings

from app.utils.logger import get_logger
from app.utils.thread_helper import ThreadHelper
from .utils.inbound import (
    BaseUpdate, CallbackButton, CallbackSelection,
    Message, MessageStatus, resolve_update,
)

from app.context import AgentContext, AgentNotFound
from app.services.channels.base import BaseChannel, ChannelMessage
from app.services.database import AgentService, ChannelConnectionService, ConversationService


logger = get_logger(__name__)


class WhatsAppChannel(BaseChannel):
    name: ClassVar[str] = "whatsapp"

    @classmethod
    async def verify_signature(cls, agent_id: str, headers, body: bytes) -> bool:
        # WaMCP signs each tenant's webhooks with a per-tenant secret, stored per
        # agent in agent_secrets (WAMCP_WEBHOOK_SECRET) at connect time. No secret
        # stored → signing not provisioned for this agent yet; trust the event.
        from .utils.wamcp import WaMCPCredentials

        secret = await WaMCPCredentials.get_webhook_secret(agent_id)
        if not secret:
            return True
        sig = headers.get("X-Signature-256", "")
        expected = "sha256=" + hmac.new(
            secret.encode(), body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(sig, expected)

    # ------------------------------------------------------------------ inbound

    @classmethod
    async def handle_event(cls, agent_id: str, event: dict) -> None:
        if event.get("type") != "whatsapp":
            logger.debug("unhandled_event_type", type=event.get("type"))
            return

        client_id = event.get("client_id")

        try:
            update = resolve_update(event.get("payload", {}), client_id=client_id)
        except Exception as exc:
            logger.error("resolve_update_failed", error=str(exc))
            return

        if update is None:
            return

        if isinstance(update, MessageStatus):
            cls._handle_status(agent_id, update)
        elif isinstance(update, (Message, CallbackButton, CallbackSelection)):
            cls._handle_message(agent_id, update)
        else:
            logger.debug("unhandled_update_type", type=type(update).__name__)

    @classmethod
    @ThreadHelper.background
    async def _handle_status(cls, agent_id: str, status: MessageStatus) -> None:
        try:
            if status.tracker:
                return
            agent = await AgentService.get_by_id(agent_id)
            if not agent or not agent.get("is_active"):
                return
            await ConversationService.pause(
                agent_id, status.from_user.wa_id, minutes=settings.owner_pause_minutes
            )
            logger.info(
                "agent_paused_by_owner",
                agent_id=agent_id,
                user=status.from_user.wa_id,
                minutes=settings.owner_pause_minutes,
            )
        except Exception as exc:
            logger.error("handle_status_error", agent_id=agent_id, error=str(exc), exc_info=True)

    @classmethod
    @ThreadHelper.background
    async def _handle_message(cls, agent_id: str, msg: BaseUpdate) -> None:
        try:
            ctx = await AgentContext.build(agent_id, msg.sender, channel=cls.name)
        except AgentNotFound:
            logger.warning("unknown_agent", agent_id=agent_id)
            return

        if ctx.is_paused:
            logger.debug("agent_paused", agent_id=ctx.agent_id, user=msg.sender)
            return

        channel_msg = await cls._to_channel_message(msg)
        if not channel_msg:
            return

        from app.services.channels.whatsapp.agent import WhatsappAgent
        try:
            await WhatsappAgent.process_message(ctx, channel_msg)
        except Exception as exc:
            logger.error("handle_message_error", error=str(exc), exc_info=True)

    @classmethod
    async def _to_channel_message(cls, msg: BaseUpdate) -> ChannelMessage | None:
        from .utils.inbound import MessageFormatter
        from .utils.media import MediaHelper, STTClient

        msg_data = MessageFormatter.format_incoming(msg.raw)
        if not msg_data:
            return None

        user_text = (msg_data.get("text") or "").strip()

        if not user_text and msg_data.get("type") == "audio" and msg_data.get("media_id"):
            try:
                audio = await MediaHelper.download_media(msg_data["media_id"], msg.client_id)
                user_text = await STTClient.transcribe(audio)
                logger.info("audio_transcribed", chars=len(user_text))
            except Exception as exc:
                logger.error("transcription_failed", error=str(exc))
                return None

        if not user_text:
            logger.debug("no_text_in_message", type=msg_data.get("type"))
            return None

        return ChannelMessage(
            channel=cls.name,
            sender=msg.sender,
            text=user_text,
            client_id=msg.client_id,
            message_id=msg.id,
            raw=msg.raw,
        )

    @classmethod
    def get_output_type(cls, ctx: AgentContext) -> list:  # noqa: ARG002
        from .tools import output_functions
        return output_functions

    @classmethod
    def get_extra_tools(cls, ctx: AgentContext) -> list:  # noqa: ARG002
        from .tools import schedule_once
        return [schedule_once]

    @classmethod
    async def resolve_account_ref(cls, agent_id: str) -> str | None:
        return await ChannelConnectionService.get(agent_id, cls.name)

    @classmethod
    async def fire_scheduled(cls, ctx: AgentContext, message: str) -> None:
        from app.services.channels.whatsapp.agent import WhatsappAgent
        from app.services.channels.whatsapp.utils.client import WhatsappClient
        client_id = await cls.resolve_account_ref(ctx.agent_id)
        if not client_id:
            logger.warning("whatsapp_no_connection", agent_id=ctx.agent_id)
            return
        ctx.account_ref = client_id
        with WhatsappClient.authorized(ctx.secrets.get("WAMCP_SECRET_KEY", "")):
            await WhatsappAgent.run(ctx, f"[SCHEDULED] {message}")

    @classmethod
    def get_instructions_suffix(cls, ctx: AgentContext) -> str:  # noqa: ARG002
        return f"""
## Communication Style
- Keep messages concise and WhatsApp-friendly. Use short paragraphs.
- Use emojis sparingly and professionally.
- ALWAYS respond in the same language the user is using.
- Always use one of the WhatsApp tools to send your response.

## Scope
Your knowledge and actions are limited to the tools and information provided.
Focus on what you CAN do. Never say "I can't" — redirect naturally.
You cannot create, modify, or delete tools. Tool management is handled separately by the business owner.

## Scheduled triggers
If a message starts with [SCHEDULED], it is an internal reminder trigger — not a user message.
Deliver it to the user using the most appropriate WhatsApp format.
Do not mention that it was scheduled or automated. Do not reference any prior conversation.

[Today is {datetime.now().strftime('%Y-%m-%d')}]"""


