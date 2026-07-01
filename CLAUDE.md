# Agent Builder — Dev Guide

## Commands

```bash
uv run uvicorn app.main:app --reload --port 8000   # run server
.venv/bin/pytest tests/ -v                         # run tests
```

## Architecture

### Channel layer
- `app/services/channels/base.py` — `BaseChannel` ABC + `ChannelMessage` dataclass
- `app/services/channels/registry.py` — maps channel name → class (not instance)
- `app/services/channels/whatsapp/channel.py` — WhatsApp implementation; `_handle_message` is `@ThreadHelper.background`
- New channel: implement `BaseChannel`, call `registry.register(MyChannel)` in `main.py`

### Agent layer
- `app/services/agent/channel/agent.py` — `BaseChannelAgent`: single shared `Agent` instance, fully usable as-is
  - `get_instructions(ctx)` → system prompt (override to append channel suffix)
  - `get_base_tools(ctx)` → knowledge search
  - `get_channel_tools(ctx)` → channel-specific tools
  - `get_capabilities(ctx)` → workflows + Composio
  - `process_message(msg, ctx)` → calls `run(ctx, msg.text)`, returns response
- `app/services/channels/whatsapp/agent.py` — `WhatsappAgent(BaseChannelAgent)`: overrides instructions, output type, process_message (typing indicator + client_id routing)
- Builder agent at `app/services/agent/builder/agent.py` — separate `Agent` instance, streaming via `VercelAIAdapter`

### Context / caching
- `app/context.py` — `AgentContext.build()` (classmethod) builds an `AgentContext` per message
- Agent config + secrets: `AgentContext._cache` `TTLCache(maxsize=50, ttl=30)` — keyed by `agent_id`
- Wasm modules: `LRUCache(maxsize=50)` with mtime invalidation
- Workflows: `LRUCache(maxsize=200)` with mtime invalidation
- tools.json: `LRUCache(maxsize=500)` with mtime invalidation
- Call `AgentContext.invalidate_cache(agent_id)` after updating agent config

### Fire-and-forget pattern
`@ThreadHelper.background` on `@classmethod` methods — order matters:
```python
@classmethod
@ThreadHelper.background
async def my_method(cls, ...):
    ...
```
Applied to: `WhatsAppChannel._handle_message`, `Communicator.indicate_typing`, `MessageService.save`

### Composio
- `app/utils/composio/capability.py` — `ComposioCapability(AbstractCapability)`, keyed by `agent_id`
- Channel agent: `manage_connection=False` (users execute tools)
- Builder agent: `manage_connection=True` (owner connects integrations)
- `ComposioAuthService.list_by_agent(agent_id)` fetches connections

### Scheduler
- Firing is **external**: Supabase pg_cron selects due jobs and POSTs each to
  `POST /api/v1/scheduler/run` (`app/api/v1/scheduler.py`, shared-secret header
  `X-Scheduler-Secret` = `settings.scheduler_secret`). No in-process loop.
- `scheduler.fire_job(agent_id, user_phone, message, channel)` is a pure executor —
  builds context + `channel.fire_scheduled(ctx, message)`, never touches the DB.
- One-offs: rows in `agent_scheduled_messages` (created by `schedule_message`, called from
  the Wasm host thread via `set_main_loop`); Supabase sweeps them with
  `DELETE … RETURNING` and posts the batch as a JSON array → at-most-once. The
  endpoint fires them all concurrently (`asyncio.gather`).
- Recurring: **admin-only** native pg_cron entries (one per schedule). Wasm tools
  can only create one-offs (`schedule_once`/`schedule_once_to`); the host rejects `cron`.
- `set_main_loop(loop)` still called in lifespan (for the Wasm-thread inserts).

## Test patterns

- `tests/conftest.py` — clears `AgentContext._cache` before/after each test; pre-registers `WhatsAppChannel`
- Webhook tests: `AsyncMock(return_value=None)` for `handle_event` (returns None, not mock object)
- `MessageService.save` and `EventService.log` are `@ThreadHelper.background` — mock with `MagicMock`, not `AsyncMock` (`EventService.log` is auto-mocked in conftest)

## Adding a new channel checklist

1. `app/services/channels/{name}/channel.py` — implement `BaseChannel`
   - `name: ClassVar[str]` — unique slug
   - `handle_event` — parse inbound, call `_handle_message` (decorate with `@ThreadHelper.background` if async)
   - `get_instructions_suffix` — channel-specific prompt text
   - `fire_scheduled` — deliver scheduled messages
   - `verify_signature(headers, body)` — optional; override to authenticate inbound
     webhooks (default trusts all). The `/api/v1/channels/{channel}/{id}` endpoint
     calls it on the raw body and 401s on failure.
2. Optionally `app/services/channels/{name}/agent.py` — subclass `BaseChannelAgent` only if you need custom output types, extra tools, or routing
3. `app/main.py` — import both and register together:
   ```python
   from app.services.channels.{name}.channel import MyChannel
   from app.services.channels.{name}.agent import MyChannelAgent
   # in lifespan:
   registry.register(MyChannel, MyChannelAgent)
   ```
4. `tests/conftest.py` — register in test fixture
