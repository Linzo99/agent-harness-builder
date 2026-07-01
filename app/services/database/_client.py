from __future__ import annotations

import httpx
from supabase import AsyncClient, acreate_client
from supabase import AsyncClientOptions

from app.config import settings

_client: AsyncClient | None = None


async def _create() -> AsyncClient:
    # Force HTTP/1.1 — HTTP/2 GOAWAY frames on idle connections cause
    # httpx.RemoteProtocolError when the singleton client is reused.
    # Generous write/read timeouts: storage uploads push up to 10 MB
    # through this same client (httpx defaults to 5s, which WriteTimeouts).
    return await acreate_client(
        settings.supabase_url,
        settings.supabase_service_key,
        options=AsyncClientOptions(
            httpx_client=httpx.AsyncClient(
                http2=False,
                timeout=httpx.Timeout(30.0, connect=10.0, read=60.0, write=120.0),
            )
        ),
    )


async def get_client() -> AsyncClient:
    global _client
    if _client is None:
        _client = await _create()
    return _client


def _one(res) -> dict | None:
    if res and res.data:
        return res.data[0]
    return None
