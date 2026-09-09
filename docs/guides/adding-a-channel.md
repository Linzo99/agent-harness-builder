# Adding a Channel

> For backend engineers adding support for a new messaging platform (e.g. Telegram, SMS, Discord).

This guide provides step-by-step instructions to implement, register, and verify a new communication channel on the Agent Builder platform.

## Goal
Implement a new channel adapter, verify its webhook signatures, and enable both inbound message handling and scheduled outbound delivery.

## Prerequisites
- A working local development environment (`uv sync`).
- Familiarity with the [`BaseChannel`](../concepts/channels.md) interface (`app/services/channels/base.py:30-87`).

## Step 1: Implement the Channel Adapter

Create `app/services/channels/{name}/channel.py` and subclass `BaseChannel`:

```python
from __future__ import annotations
from typing import ClassVar, Mapping
from app.services.channels.base import BaseChannel, ChannelMessage
from app.context import AgentContext
from app.services.agent.channel.agent import BaseChannelAgent
from app.utils.thread_helper import ThreadHelper

class CustomChannel(BaseChannel):
    name: ClassVar[str] = "custom"

    @classmethod
    async def verify_signature(
        cls, agent_id: str, headers: Mapping[str, str], body: bytes
    ) -> bool:
        # Validate inbound webhook HMAC or secret header; return True if valid
        return headers.get("x-custom-secret") == "expected-secret"

    @classmethod
    async def resolve_account_ref(cls, agent_id: str) -> str | None:
        # Resolve sending account handle for outbound fires
        return "default_account"

    @classmethod
    async def handle_event(cls, agent_id: str, event: dict) -> None:
        # Normalize event into ChannelMessage and pass to _handle_message
        msg = ChannelMessage(
            channel=cls.name,
            sender=event["sender_id"],
            text=event["message_text"],
            client_id="default_account",
            message_id=event.get("message_id", ""),
            raw=event,
        )
        await cls._handle_message(agent_id, msg)

    @classmethod
    @ThreadHelper.background
    async def _handle_message(cls, agent_id: str, msg: ChannelMessage) -> None:
        ctx = await AgentContext.build(agent_id=agent_id, sender=msg.sender, channel=cls.name)
        agent = cls.agent_class() if cls.agent_class else BaseChannelAgent()
        await agent.process_message(msg, ctx)

    @classmethod
    def get_output_type(cls, ctx: AgentContext) -> list:
        return []

    @classmethod
    def get_instructions_suffix(cls, ctx: AgentContext) -> str:
        return "\nYou are responding via Custom Channel. Keep responses under 500 characters."

    @classmethod
    async def fire_scheduled(cls, ctx: AgentContext, message: str) -> None:
        # Call external platform API to deliver message
        pass
```

## Step 2: (Optional) Subclass the Channel Agent

If your channel requires custom output tools or routing, create `app/services/channels/{name}/agent.py` subclassing `BaseChannelAgent` (`CLAUDE.md:86`):

```python
from app.services.agent.channel.agent import BaseChannelAgent

class CustomChannelAgent(BaseChannelAgent):
    pass
```

## Step 3: Register the Channel in Application Lifespan

Register the new channel and agent class in `app/main.py:36-37`:

```python
from app.services.channels.custom.channel import CustomChannel
from app.services.channels.custom.agent import CustomChannelAgent
from app.services.channels import registry

# Inside lifespan context manager:
registry.register(CustomChannel, CustomChannelAgent)
```

## Step 4: Verification

1. Start the development server:
   ```bash
   uv run uvicorn app.main:app --reload --port 8000
   ```
2. Send a test webhook payload to the channel endpoint (`app/api/v1/channels.py:13`):
   ```bash
   curl -X POST "http://localhost:8000/api/v1/channels/custom/<AGENT_ID>" \
     -H "Content-Type: application/json" \
     -H "x-custom-secret: expected-secret" \
     -d '{"sender_id": "user123", "message_text": "Hello world"}'
   ```
3. Verify that the endpoint returns `200 OK` (or `{"status": "ok"}`).

## Troubleshooting

- **Webhook returns 401 Unauthorized**: Check that `verify_signature` logic matches the inbound request headers and body (`app/services/channels/base.py:51-62`).
- **Missing channel error (404)**: Verify that `registry.register()` was called during server lifespan startup (`app/main.py:36-37`).
