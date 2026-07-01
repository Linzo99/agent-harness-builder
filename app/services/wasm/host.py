"""Wasmtime host — loads and runs customer Rust .wasm tool binaries in isolation.

Protocol (stdin → stdout):
  input:  {"tool": "<name>", "params": {...}}
  output: {"success": true,  "result": {...}}
        | {"success": false, "error":  "..."}

The workspace is preopened as /workspace inside the module.
Rust tools access it via std::fs which maps directly to WASI syscalls.

Module cache
────────────
LRUCache (cachetools), bounded to wasm_max_modules, keyed by agent_id.
Each entry stores (mtime, Module):
  • hit  + same mtime → reuse (LRU order updated automatically)
  • hit  + new  mtime → tool was rebuilt → recompile, replace in place
  • miss              → compile, store; oldest entry auto-evicted when full
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import structlog
from cachetools import LRUCache

from app.config import settings
from app.services.wasm import host_http, host_schedule
from app.services.wasm.config import WasiSandboxConfig

logger = structlog.get_logger()

_executor = ThreadPoolExecutor(max_workers=settings.wasm_max_workers, thread_name_prefix="wasm")

_engine: Any = None
_linker: Any = None
# Engine/linker init is once-only but NOT idempotent: registering host_http on a
# linker twice raises "defined twice". Two executor threads can both see
# `_engine is None` on first use, so guard init with a lock.
_engine_lock = threading.Lock()

# LRU module cache: agent_id → (mtime, Module). LRUCache evicts the least-recently-used
# entry automatically when maxsize is exceeded — no manual eviction needed.
_lru: LRUCache[str, tuple[float, Any]] = LRUCache(maxsize=settings.wasm_max_modules)

# Per-cache-key compile locks: ensures parallel tool calls for the same freshly-built
# module compile it exactly once rather than N times concurrently.
_compile_locks: dict[str, threading.Lock] = {}
_compile_locks_guard = threading.Lock()


def _lock_for(cache_key: str) -> threading.Lock:
    with _compile_locks_guard:
        lock = _compile_locks.get(cache_key)
        if lock is None:
            lock = threading.Lock()
            _compile_locks[cache_key] = lock
        return lock


def _get_engine():
    global _engine, _linker
    if _engine is None:
        with _engine_lock:
            if _engine is None:  # re-check inside the lock
                from wasmtime import Config, Engine, Linker
                config = Config()
                config.cache = True
                config.cranelift_opt_level = "speed"
                engine = Engine(config)
                linker = Linker(engine)
                linker.define_wasi()
                host_http.register(linker)
                host_schedule.register(linker)
                # publish only after fully built so other threads never see a
                # half-registered linker
                _linker = linker
                _engine = engine
    return _engine, _linker


def _load(wasm_path: str, cache_key: str) -> tuple[Any, Any, Any]:
    from wasmtime import Module

    engine, linker = _get_engine()
    mtime = Path(wasm_path).stat().st_mtime

    entry = _lru.get(cache_key)
    if entry and entry[0] == mtime:
        return engine, entry[1], linker

    # miss, or the tool was rebuilt (mtime changed). Hold this key's compile lock so
    # parallel calls compile it once, not N times.
    with _lock_for(cache_key):
        # re-check: another thread may have compiled while we waited
        entry = _lru.get(cache_key)
        if entry and entry[0] == mtime:
            return engine, entry[1], linker

        module = Module.from_file(engine, wasm_path)
        _lru[cache_key] = (mtime, module)  # LRUCache auto-evicts LRU entry if at capacity
        logger.info("wasm_module_compiled", key=cache_key, path=wasm_path)

    return engine, module, linker


class WasmHost:
    def __init__(
        self,
        wasm_path: str,
        workspace_path: str,
        agent_id: str = "",
        user_phone: str = "",
        channel: str = "whatsapp",
        sandbox: WasiSandboxConfig | None = None,
    ):
        self.wasm_path = wasm_path
        self.workspace_path = workspace_path
        self.agent_id = agent_id
        self.user_phone = user_phone
        self.channel    = channel
        self.cache_key  = agent_id or wasm_path
        self.sandbox    = sandbox or WasiSandboxConfig(workspace_path=workspace_path)

    async def call_tool(self, tool_name: str, params: dict) -> dict:
        input_data = json.dumps({"tool": tool_name, "params": params})
        try:
            loop = asyncio.get_running_loop()
            return await asyncio.wait_for(
                loop.run_in_executor(_executor, self._run, input_data),
                timeout=settings.wasm_timeout,
            )
        except asyncio.TimeoutError:
            logger.error("wasm_timeout", tool=tool_name, key=self.cache_key)
            return {"success": False, "error": "execution timeout"}
        except Exception as exc:
            logger.error("wasm_error", tool=tool_name, error=str(exc))
            return {"success": False, "error": str(exc)}

    def _run(self, input_data: str) -> dict:
        try:
            from wasmtime import Store, WasiConfig

            engine, module, linker = _load(self.wasm_path, self.cache_key)

            host_http.set_policy(self.sandbox.allowed_hosts)
            host_schedule.set_context(self.agent_id, self.user_phone, self.channel)

            with tempfile.NamedTemporaryFile(mode="wb", suffix=".in", delete=False) as f:
                f.write(input_data.encode())
                stdin_path = f.name

            try:
                stdout_chunks: list[bytes] = []

                config = WasiConfig()
                config.stdin_file = stdin_path
                config.stdout_custom = stdout_chunks.append
                config.inherit_stderr()
                self.sandbox.apply_to_wasi_config(config)

                store = Store(engine)
                store.set_wasi(config)

                instance = linker.instantiate(store, module)
                instance.exports(store)["_start"](store)

                return json.loads(b"".join(stdout_chunks).decode())
            finally:
                os.unlink(stdin_path)

        except Exception as exc:
            return {"success": False, "error": str(exc)}
