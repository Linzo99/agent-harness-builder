"""WhatsApp Agent Platform — FastAPI entry point."""
from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import admin_router, webhook_router, channel_router, scheduler_router
from app.services.agent.builder.mcp import mcp
from app.services.channels import registry
from app.services.channels.whatsapp.channel import WhatsAppChannel
from app.services.channels.whatsapp.agent import WhatsappAgent
from app.services.channels.web.channel import WebChannel
from app.services.channels.web.agent import WebAgent
from app.services.cron.scheduler import Scheduler
from app.services.channels.whatsapp.utils.client import WhatsappClient
from app.config import settings
from app.services.database import init_db
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Builder MCP server (external harnesses) — mounted at /mcp
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_app.lifespan(app):
        registry.register(WhatsAppChannel, WhatsappAgent)
        registry.register(WebChannel, WebAgent)

        await init_db()
        Path(settings.volumes_base_path).mkdir(parents=True, exist_ok=True)
        # Captured so Wasm-thread schedule_* inserts can hop back onto the loop.
        # Due jobs are fired by the reserved /api/v1/scheduler/run endpoint
        # (driven by Supabase pg_cron), not an in-process loop.
        Scheduler.set_main_loop(asyncio.get_running_loop())
        logger.info("platform_started", supabase=settings.supabase_url, env=settings.environment)
        yield
        await WhatsappClient.close()
        logger.info("platform_stopped")


app = FastAPI(
    title="WhatsApp Agent Platform",
    version="0.1.0",
    lifespan=lifespan,
    **({"docs_url": None, "redoc_url": None, "openapi_url": None}
       if settings.environment != "development" else {}),
)

# allow_credentials=True requires explicit origins (not "*").
# Use configured origins with credentials, or fall back to wildcard without credentials.
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.mount("/mcp", mcp_app)
app.include_router(admin_router)
app.include_router(channel_router)
app.include_router(webhook_router)
app.include_router(scheduler_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
