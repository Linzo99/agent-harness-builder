from __future__ import annotations

import asyncio
import concurrent.futures
from functools import wraps
from typing import Any, Awaitable, Callable, TypeVar

from app.utils.logger import get_logger

logger = get_logger(__name__)
T = TypeVar("T")

# Strong refs to in-flight fire-and-forget tasks. Without this, asyncio only
# holds a weak ref and can garbage-collect a task mid-run (see asyncio docs).
_background_tasks: set[asyncio.Task] = set()


class ThreadHelper:

    @classmethod
    def background(cls, func: Callable[..., Any]) -> Callable[..., asyncio.Task]:
        """Decorator: runs the wrapped function as a fire-and-forget asyncio Task."""
        @wraps(func)
        def wrapper(*args, **kwargs):
            coro = (
                func(*args, **kwargs)
                if asyncio.iscoroutinefunction(func)
                else asyncio.to_thread(func, *args, **kwargs)
            )
            task = asyncio.create_task(coro)
            _background_tasks.add(task)
            task.add_done_callback(_background_tasks.discard)
            return task
        return wrapper

    @classmethod
    def sync(cls, coro: Awaitable[T], timeout: float | None = None) -> T:
        """Run a coroutine synchronously.

        Safe to call from a ThreadPoolExecutor worker: schedules the coroutine
        on the running event loop in the main thread via run_coroutine_threadsafe.
        Falls back to asyncio.run() when no event loop is running anywhere.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # No running loop in any thread — safe to create one
            return asyncio.run(coro)

        future = asyncio.run_coroutine_threadsafe(coro, loop)
        try:
            return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            future.cancel()
            raise TimeoutError("Sync call timed out")

    @classmethod
    def sync_task(cls, task: asyncio.Task[T] | Awaitable[T], timeout: float | None = None) -> T:
        """Run an already-created Task (or any Awaitable) synchronously.

        Wraps with wait_for so the timeout cancels the task cleanly.
        """
        return cls.sync(asyncio.wait_for(task, timeout=timeout), timeout=None)
