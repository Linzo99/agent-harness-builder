# Channels

> For developers integrating messaging platforms and custom transport layers.

The channel layer provides a decoupled, stateless abstraction over diverse communication platforms (e.g. WhatsApp, web chat, SMS). The core agent runtime processes normalized messages and remains completely agnostic to platform-specific delivery protocols.

## The Channel Model

```mermaid
classDiagram
    class BaseChannel {
        +String name
        +resolve_account_ref(agent_id) String
        +verify_signature(agent_id, headers, body) bool
        +handle_event(agent_id, event) void
        +get_output_type(ctx) list
        +get_extra_tools(ctx) list
        +get_instructions_suffix(ctx) String
        +fire_scheduled(ctx, message) void
    }
    class WhatsAppChannel {
        +name = "whatsapp"
        +handle_event(agent_id, event)
        +fire_scheduled(ctx, message)
    }
    class WebChannel {
        +name = "web"
        +handle_event(agent_id, event)
        +fire_scheduled(ctx, message)
    }
    BaseChannel <|-- WhatsAppChannel
    BaseChannel <|-- WebChannel
```

## Channel Abstraction Interface

Every channel implements the `BaseChannel` abstract base class (`app/services/channels/base.py:30-87`):

| Method / Attribute | Signature / Type | Purpose |
|---|---|---|
| `name` | `ClassVar[str]` | Unique channel identifier slug (e.g., `"whatsapp"`, `"web"`). |
| `agent_class` | `ClassVar[type]` | Associated `BaseChannelAgent` class handling channel-specific prompt suffixes or tools. |
| `verify_signature` | `async (agent_id, headers, body) -> bool` | Authenticates inbound webhook payloads using cryptographic signatures (`app/services/channels/base.py:51-62`). Returns `401` on mismatch. |
| `resolve_account_ref` | `async (agent_id) -> str \| None` | Resolves the business account identifier (e.g., WABA client ID) required for scheduled outbound messages (`app/services/channels/base.py:41-48`). |
| `handle_event` | `async (agent_id, event) -> Any` | Ingests and normalizes raw platform events into `ChannelMessage` instances (`app/services/channels/base.py:65-67`). |
| `get_output_type` | `(ctx) -> list` | Declares channel-specific structured tool output types exposed to the LLM (`app/services/channels/base.py:70-72`). |
| `get_extra_tools` | `(ctx) -> list` | Declares channel-specific tools, such as `schedule_once` (`app/services/channels/base.py:75-77`). |
| `get_instructions_suffix` | `(ctx) -> str` | System prompt instructions specific to the channel's media capabilities and formatting rules (`app/services/channels/base.py:80-82`). |
| `fire_scheduled` | `async (ctx, message) -> None` | Delivers scheduled outbound messages through the channel's API (`app/services/channels/base.py:85-87`). |

## Normalised Inbound Messages

Platform webhooks are parsed into a uniform `ChannelMessage` dataclass (`app/services/channels/base.py:19-28`):

- `channel`: Platform identifier string.
- `sender`: User identifier (e.g., phone number or session token).
- `text`: Resolved message text (audio voice notes are transcribed to text before dispatch).
- `client_id`: Business account ID on the channel for routing replies.
- `message_id`: Platform-specific message ID.
- `raw`: Original dictionary payload for channel-specific context.

## Built-in Channel Implementations

1. **WhatsApp Channel (`WhatsAppChannel`)**:
   - Location: `app/services/channels/whatsapp/channel.py:44-124`.
   - Features: Audio note transcription using Groq Whisper (`app/config.py:31`), typing indicators (`app/services/channels/whatsapp/utils/client.py:121`), interactive button and list payloads, and signature verification.
2. **Web Channel (`WebChannel`)**:
   - Location: `app/services/channels/web/channel.py:13-75`.
   - Features: Direct synchronous responses for browser web chat interfaces.
