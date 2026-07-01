"""Host-provided HTTP import for Wasm tools.

Wasm tools cannot open sockets (wasip1 has no network layer). Instead they call
the imported `host.host_http(ptr, len) -> u64` function. The host performs the
request with httpx and writes the response back into guest memory.

This keeps the sandbox sealed — every outbound request goes through host code,
so domains can be allow-listed, logged, and rate-limited per customer.

Guest ABI
─────────
  guest exports:  alloc(size: u32) -> u32        (host writes the response here)
                  memory                          (linear memory)
  guest imports:  host_http(ptr: u32, len: u32) -> u64

Request  (guest → host, JSON at ptr/len):
  {"method": "GET", "url": "https://…", "headers": {...}, "body": "..."}
Response (host → guest, JSON, packed as (ptr << 32) | len):
  {"status": 200, "headers": {...}, "body": "..."}
  | {"error": "..."}
"""
from __future__ import annotations

import json
import threading

import httpx
import structlog

from app.config import settings

logger = structlog.get_logger()

# Per-call policy set by the executing thread before instantiation.
# allowed_hosts = None  → allow all; a list → only those hostnames are reachable.
_policy = threading.local()


def set_policy(allowed_hosts: list[str] | None) -> None:
    _policy.allowed_hosts = allowed_hosts


def _host_allowed(url: str) -> bool:
    allowed = getattr(_policy, "allowed_hosts", None)
    if allowed is None:
        return True
    host = httpx.URL(url).host
    return host in allowed


def _perform(req: dict) -> dict:
    url = req.get("url", "")
    if not url:
        return {"error": "missing url"}
    if not _host_allowed(url):
        return {"error": f"host not allowed: {httpx.URL(url).host}"}

    try:
        with httpx.Client(timeout=settings.wasm_http_timeout, follow_redirects=True) as client:
            r = client.request(
                req.get("method", "GET").upper(),
                url,
                headers=req.get("headers") or {},
                content=(req.get("body") or None),
            )
        return {"status": r.status_code, "headers": dict(r.headers), "body": r.text}
    except Exception as exc:
        logger.warning("host_http_failed", url=url, error=str(exc))
        return {"error": str(exc)}


def host_http(caller, ptr: int, length: int) -> int:
    """Linker callback — reads request from guest memory, returns packed (ptr<<32)|len."""
    memory = caller.get("memory")
    alloc = caller.get("alloc")
    if memory is None or alloc is None:
        # A tool that imports host_http must export `memory` and `alloc`.
        raise RuntimeError("guest module must export `memory` and `alloc` to use host_http")

    request_raw = bytes(memory.read(caller, ptr, ptr + length))
    try:
        request = json.loads(request_raw)
    except json.JSONDecodeError as exc:
        response = {"error": f"invalid request json: {exc}"}
    else:
        response = _perform(request)

    data = json.dumps(response).encode()
    out_ptr = alloc(caller, len(data))        # reentrant call into the guest
    memory.write(caller, data, out_ptr)
    return (out_ptr << 32) | len(data)


def register(linker) -> None:
    """Define host.host_http on the given linker (called once at engine setup)."""
    from wasmtime import FuncType, ValType

    ty = FuncType([ValType.i32(), ValType.i32()], [ValType.i64()])
    linker.define_func("host", "host_http", ty, host_http, access_caller=True)
