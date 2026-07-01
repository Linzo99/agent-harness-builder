"""Host-provided schedule import for Wasm tools.

Guest ABI (identical shape to host_http):
  guest imports:  host_schedule(ptr: u32, len: u32) -> u64

Request  (guest → host, JSON at ptr/len):
  {"message": "...", "delay_minutes": 30}     — one-shot
  {"message": "...", "cron": "0 9 * * 1"}     — recurring
Response (host → guest, JSON packed as (ptr<<32)|len):
  {"ok": true, "id": "<uuid>"}
  | {"error": "..."}

Context (agent_id + user_phone) is injected by WasmHost via thread-local
before the wasm call starts — the tool never sees or controls who gets the message.
"""
from __future__ import annotations

import json
import threading

import structlog

logger = structlog.get_logger()

_ctx = threading.local()


def set_context(agent_id: str, user_phone: str, channel: str = "whatsapp") -> None:
    _ctx.agent_id  = agent_id
    _ctx.user_phone = user_phone
    _ctx.channel    = channel


def host_schedule(caller, ptr: int, length: int) -> int:
    memory = caller.get("memory")
    alloc  = caller.get("alloc")
    if memory is None or alloc is None:
        raise RuntimeError("guest must export `memory` and `alloc` to use host_schedule")

    raw = bytes(memory.read(caller, ptr, ptr + length))
    try:
        req = json.loads(raw)
    except json.JSONDecodeError as exc:
        response = {"error": f"invalid json: {exc}"}
    else:
        response = _perform(req)

    data    = json.dumps(response).encode()
    out_ptr = alloc(caller, len(data))
    memory.write(caller, data, out_ptr)
    return (out_ptr << 32) | len(data)


def _perform(req: dict) -> dict:
    from app.services.cron.scheduler import Scheduler

    agent_id   = getattr(_ctx, "agent_id", "")
    user_phone = getattr(_ctx, "user_phone", "")
    channel    = getattr(_ctx, "channel", "whatsapp")

    if not agent_id or not user_phone:
        return {"error": "schedule context not set — missing agent_id or user_phone"}

    message = req.get("message", "").strip()
    if not message:
        return {"error": "'message' is required"}

    # Recurring (cron) schedules are owner/admin-only — tools can only set
    # one-shot reminders. Reject any cron request at the host boundary.
    if req.get("cron"):
        return {"error": "recurring schedules are not available to tools"}

    # 'to' lets the tool address a specific number (e.g. a customer's customer).
    # Falls back to the conversation user_phone if not provided.
    to = req.get("to", "").strip() or user_phone
    if not to:
        return {"error": "recipient phone number not available"}

    try:
        job_id = Scheduler.schedule_message(
            agent_id=agent_id,
            user_phone=to,
            message=message,
            channel=channel,
            delay_minutes=req.get("delay_minutes"),
        )
        logger.info("host_schedule_queued", agent_id=agent_id, job_id=job_id)
        return {"ok": True, "id": job_id}
    except Exception as exc:
        logger.warning("host_schedule_failed", error=str(exc))
        return {"error": str(exc)}


def register(linker) -> None:
    from wasmtime import FuncType, ValType
    ty = FuncType([ValType.i32(), ValType.i32()], [ValType.i64()])
    linker.define_func("host", "host_schedule", ty, host_schedule, access_caller=True)
