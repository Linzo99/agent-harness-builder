"""Supabase Storage helpers for knowledge-base file sources.

Originals live in the private 'knowledge' bucket under
{agent_id}/{kb_id}/{source_uid}/{filename}; conversion to markdown happens
via a short-lived signed URL handed to markdown.new.
"""
from __future__ import annotations

import re

from app.services.database._client import get_client

BUCKET = "knowledge"

_SAFE_NAME = re.compile(r"[^a-zA-Z0-9._-]+")


def safe_filename(filename: str) -> str:
    return _SAFE_NAME.sub("_", filename).strip("._") or "file"


async def upload_file(path: str, data: bytes, content_type: str | None = None) -> None:
    db = await get_client()
    await db.storage.from_(BUCKET).upload(
        path, data, {"content-type": content_type or "application/octet-stream"}
    )


async def signed_url(path: str, expires_in: int = 3600) -> str:
    db = await get_client()
    res = await db.storage.from_(BUCKET).create_signed_url(path, expires_in)
    url = res.get("signedURL") or res.get("signedUrl")
    if not url:
        raise RuntimeError(f"Could not create signed URL for {path!r}")
    return url


async def remove_files(paths: list[str]) -> None:
    if not paths:
        return
    db = await get_client()
    await db.storage.from_(BUCKET).remove(paths)
