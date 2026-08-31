import structlog

# Render exceptions as a plain (fast) traceback. structlog's default
# ConsoleRenderer uses rich's pretty tracebacks, which lay out nested
# tables/panels *synchronously* — for a large exception (e.g. an agent error
# carrying the full message history) rich's layout engine can block the event
# loop for a very long time, freezing the whole server. Plain text is O(n).
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
        structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S"),
        structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback),
    ],
    cache_logger_on_first_use=True,
)


def get_logger(name: str):
    return structlog.get_logger(name)
