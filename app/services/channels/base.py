"""Channel abstraction layer.

Each channel (WhatsApp, Telegram, SMS, …) implements BaseChannel.
The rest of the platform only ever sees ChannelMessage — a normalised
inbound event — and calls channel methods to send replies.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from collections.abc import Mapping

    from app.context import AgentContext


@dataclass
class ChannelMessage:
    """Normalised inbound message, channel-agnostic."""
    channel: str        # "whatsapp" | "telegram" | …
    sender: str         # user identifier in this channel's terms
    text: str           # resolved text (audio already transcribed)
    client_id: str      # business's account ID on this channel (for routing replies)
    message_id: str     # platform message ID
    raw: dict           # original payload for channel-specific operations


class BaseChannel(ABC):
    """Contract every channel must fulfil.

    All methods are classmethods — channels are stateless and never instantiated.
    Register the class itself: registry.register(MyChannel)
    """

    name: ClassVar[str]
    agent_class: ClassVar = None  # set by the channel's agent module to avoid circular imports

    @classmethod
    async def resolve_account_ref(cls, agent_id: str) -> str | None:
        """The channel account this agent sends as (-> AgentContext.account_ref).

        Inbound never needs this — the account arrives in the event. A scheduled
        fire has no event, so it resolves the sending account through here. Returns
        None for channels that need no account handle (e.g. web).
        """
        return None

    @classmethod
    async def verify_signature(
        cls, agent_id: str, headers: Mapping[str, str], body: bytes
    ) -> bool:
        """Authenticate an inbound webhook before it's dispatched.

        Default trusts the request. Channels whose platform signs its webhooks
        (HMAC, shared secret header, …) should override this to verify against
        `headers`/`body` and return False on mismatch — the endpoint rejects
        with 401 when it does. `agent_id` lets a channel look up a per-agent /
        per-tenant signing secret.
        """
        return True

    @classmethod
    @abstractmethod
    async def handle_event(cls, agent_id: str, event: dict) -> None:
        """Parse and dispatch a raw inbound event from the channel's platform."""

    @classmethod
    @abstractmethod
    def get_output_type(cls, ctx: AgentContext) -> list:
        """Channel-specific output tools exposed to the LLM (TextOutput / ToolOutput list)."""

    @classmethod
    def get_extra_tools(cls, ctx: AgentContext) -> list:  # noqa: ARG002
        """Additional function tools beyond output tools (e.g. schedule_once)."""
        return []

    @classmethod
    @abstractmethod
    def get_instructions_suffix(cls, ctx: AgentContext) -> str:
        """Channel-specific text appended to the agent's system prompt."""

    @classmethod
    @abstractmethod
    async def fire_scheduled(cls, ctx: AgentContext, message: str) -> None:
        """Deliver a scheduled message through this channel."""

