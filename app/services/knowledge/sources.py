"""Register knowledge-base sources (text, url, file) in the KB's sources JSONB.

Each add_*_source validates the KB, appends a pending source record, and —
unless enqueue_only=True — runs ingestion immediately. API endpoints pass
enqueue_only=True and ingest in a background task instead.
"""
from __future__ import annotations

import uuid

from .ingestion import ingest_source
from .markdown import validate_url
from .storage import safe_filename, upload_file


def _make_source(source_type: str, **kwargs) -> dict:
    return {"uid": str(uuid.uuid4()), "type": source_type, "state": "pending", "active": False, **kwargs}


async def _register(agent_id: str, kb_id: str, source: dict, *, enqueue_only: bool) -> dict:
    from app.services.database import KnowledgeService

    kb = await KnowledgeService.get_base(agent_id, kb_id)
    if not kb:
        raise ValueError(f"Knowledge base {kb_id!r} not found")

    sources = (kb.get("sources") or []) + [source]
    await KnowledgeService._update_sources(kb_id, sources)

    if not enqueue_only:
        await ingest_source(agent_id, kb_id, source)
    return source


async def add_text_source(
    agent_id: str, kb_id: str, content: str, name: str, *, enqueue_only: bool = False
) -> dict:
    source = _make_source("text", content=content, name=name)
    return await _register(agent_id, kb_id, source, enqueue_only=enqueue_only)


async def add_url_source(
    agent_id: str, kb_id: str, url: str, name: str | None = None, *, enqueue_only: bool = False
) -> dict:
    validate_url(url)
    source = _make_source("url", url=url, name=name or url)
    return await _register(agent_id, kb_id, source, enqueue_only=enqueue_only)


async def add_file_source(
    agent_id: str,
    kb_id: str,
    filename: str,
    data: bytes,
    content_type: str | None = None,
    name: str | None = None,
    *,
    enqueue_only: bool = False,
) -> dict:
    """Upload the original to storage, then register the source.
    Ingestion converts it via a signed URL handed to markdown.new.
    """
    clean_name = safe_filename(filename)
    source = _make_source("file", name=name or filename, filename=clean_name)
    source["storage_path"] = f"{agent_id}/{kb_id}/{source['uid']}/{clean_name}"
    await upload_file(source["storage_path"], data, content_type)
    return await _register(agent_id, kb_id, source, enqueue_only=enqueue_only)
