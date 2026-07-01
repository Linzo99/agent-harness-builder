"""Per-agent event log — owner-facing, readable by the builder agent.

Events are stored in the agent_events table (fire-and-forget inserts);
a pg_cron job purges entries older than 30 days. Oversized fields are
truncated at write time so a single fat tool result can't bloat the
builder's diagnostic context.
"""
from __future__ import annotations

import json

from pydantic_ai import RunContext
from pydantic_ai.capabilities.hooks import Hooks
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ModelResponse

from app.services.database import EventService, UsageService
from app.types.agent import AgentDeps

_MAX_FIELD_CHARS = 2000


def _truncate(value):
    if isinstance(value, str) and len(value) > _MAX_FIELD_CHARS:
        return value[:_MAX_FIELD_CHARS] + f"… [+{len(value) - _MAX_FIELD_CHARS} chars]"
    return value


def _model_name(result) -> str | None:
    """The model that actually served the run, from the last model response."""
    for msg in reversed(result.all_messages()):
        if isinstance(msg, ModelResponse) and msg.model_name:
            return msg.model_name
    return None


def log_event(agent_id: str, event_type: str, **kwargs) -> None:
    """Fire-and-forget event insert. Values are coerced to JSON-safe types."""
    payload = json.loads(json.dumps(kwargs, default=str))
    EventService.log(agent_id, event_type, {k: _truncate(v) for k, v in payload.items()})


async def _on_run_error(ctx: RunContext[AgentDeps], *, error: BaseException) -> None:
    log_event(ctx.deps.agent_id, "agent_error", error=str(error), channel=ctx.deps.channel)
    raise error


async def _on_tool_execute_error(ctx: RunContext[AgentDeps], *, call, tool_def, args, error: Exception) -> None:
    log_event(ctx.deps.agent_id, "tool_error", tool=tool_def.name, error=str(error))
    raise error


async def _after_tool_execute(ctx: RunContext[AgentDeps], *, call, tool_def, args, result):
    log_event(ctx.deps.agent_id, "tool_called", tool=tool_def.name, args=args, result=str(result))
    return result


async def _wrap_tool_execute(ctx: RunContext[AgentDeps], *, call, tool_def, args, handler) -> object:
    try:
        return await handler(args)
    except ModelRetry as exc:
        log_event(ctx.deps.agent_id, "tool_retry", tool=tool_def.name, reason=str(exc))
        raise


async def _on_output_process_error(ctx: RunContext[AgentDeps], *, output_context, output, error: Exception) -> None:
    log_event(ctx.deps.agent_id, "output_error", error=str(error), channel=ctx.deps.channel)
    raise error


async def _after_run(ctx: RunContext[AgentDeps], *, result):
    """Record the run's token usage (fire-and-forget; never breaks the run)."""
    try:
        u = result.usage
        UsageService.record(
            ctx.deps.agent_id,
            user_id=ctx.deps.sender,
            channel=ctx.deps.channel,
            model=_model_name(result),
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cache_read_tokens=u.cache_read_tokens,
            cache_write_tokens=u.cache_write_tokens,
            total_tokens=u.total_tokens,
            requests=u.requests,
            tool_calls=u.tool_calls,
        )
    except Exception:
        pass  # usage metering must never break the agent run
    return result


log_hook = Hooks(
    after_run=_after_run,
    run_error=_on_run_error,
    tool_execute=_wrap_tool_execute,
    tool_execute_error=_on_tool_execute_error,
    after_tool_execute=_after_tool_execute,
    output_process_error=_on_output_process_error,
)
