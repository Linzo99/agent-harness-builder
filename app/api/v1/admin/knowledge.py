from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, HttpUrl

from app.api.v1.deps import get_current_agent
from app.services.database import KnowledgeService
from app.services.knowledge import add_file_source, add_text_source, add_url_source, remove_files

router = APIRouter()

# Formats markdown.new can convert; size cap matches its 10 MB limit
_ALLOWED_EXTENSIONS = {
    ".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".txt", ".md",
    ".html", ".json", ".png", ".jpg", ".jpeg", ".webp",
}
_MAX_FILE_BYTES = 10 * 1024 * 1024
_MULTIPART_OVERHEAD = 8192  # boundary + headers around the file part


async def _reject_oversized_body(request: Request) -> None:
    """Refuse oversized uploads from the Content-Length header, before the body is parsed."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > _MAX_FILE_BYTES + _MULTIPART_OVERHEAD:
        raise HTTPException(status_code=413, detail="File exceeds the 10 MB limit")


async def _read_capped(file: UploadFile) -> bytes:
    """Read the upload in chunks, aborting as soon as the cap is exceeded
    (covers chunked requests that carry no Content-Length)."""
    chunks, size = [], 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > _MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds the 10 MB limit")
        chunks.append(chunk)
    return b"".join(chunks)


class KbCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None


class KbPatch(BaseModel):
    is_active: bool


class SourcePatch(BaseModel):
    active: bool


class TextSourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)


class UrlSourceCreate(BaseModel):
    url: HttpUrl
    name: str | None = None


@router.get("/knowledge")
async def list_knowledge_bases(current: dict = Depends(get_current_agent)):
    return await KnowledgeService.list_bases(current["id"])


@router.post("/knowledge", status_code=201)
async def create_knowledge_base(
    body: KbCreate,
    current: dict = Depends(get_current_agent),
):
    return await KnowledgeService.create_base(current["id"], body.name, body.description)


@router.patch("/knowledge/{kb_id}")
async def patch_knowledge_base(
    kb_id: str,
    body: KbPatch,
    current: dict = Depends(get_current_agent),
):
    updated = await KnowledgeService.set_active(current["id"], kb_id, body.is_active)
    if not updated:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return updated


@router.delete("/knowledge/{kb_id}", status_code=204)
async def delete_knowledge_base(
    kb_id: str,
    current: dict = Depends(get_current_agent),
):
    kb = await KnowledgeService.get_base(current["id"], kb_id)
    await KnowledgeService.delete_base(current["id"], kb_id)
    if kb:
        paths = [s["storage_path"] for s in (kb.get("sources") or []) if s.get("storage_path")]
        await remove_files(paths)


@router.patch("/knowledge/{kb_id}/sources/{source_uid}")
async def patch_source(
    kb_id: str,
    source_uid: str,
    body: SourcePatch,
    current: dict = Depends(get_current_agent),
):
    updated = await KnowledgeService.set_source_active(current["id"], kb_id, source_uid, body.active)
    if not updated:
        raise HTTPException(status_code=404, detail="Source not found")
    return updated


@router.delete("/knowledge/{kb_id}/sources/{source_uid}", status_code=204)
async def delete_source(
    kb_id: str,
    source_uid: str,
    current: dict = Depends(get_current_agent),
):
    removed = await KnowledgeService.delete_source(current["id"], kb_id, source_uid)
    if removed and removed.get("storage_path"):
        await remove_files([removed["storage_path"]])


@router.post("/knowledge/{kb_id}/sources/text", status_code=202)
async def add_source_text(
    kb_id: str,
    body: TextSourceCreate,
    background_tasks: BackgroundTasks,
    current: dict = Depends(get_current_agent),
):
    try:
        source = await add_text_source(current["id"], kb_id, body.content, body.name, enqueue_only=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    background_tasks.add_task(_run_ingestion, current["id"], kb_id, source)
    return source


@router.post("/knowledge/{kb_id}/sources/url", status_code=202)
async def add_source_url(
    kb_id: str,
    body: UrlSourceCreate,
    background_tasks: BackgroundTasks,
    current: dict = Depends(get_current_agent),
):
    url = str(body.url)
    try:
        source = await add_url_source(current["id"], kb_id, url, body.name, enqueue_only=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    background_tasks.add_task(_run_ingestion, current["id"], kb_id, source)
    return source


@router.post("/knowledge/{kb_id}/sources/{source_uid}/reindex", status_code=202)
async def reindex_source(
    kb_id: str,
    source_uid: str,
    background_tasks: BackgroundTasks,
    current: dict = Depends(get_current_agent),
):
    """Re-run ingestion for an existing source — no re-upload needed.
    Files convert from the stored original, URLs are re-fetched, text re-chunks."""
    kb = await KnowledgeService.get_base(current["id"], kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    source = next((s for s in (kb.get("sources") or []) if s.get("uid") == source_uid), None)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    background_tasks.add_task(_run_ingestion, current["id"], kb_id, source)
    return {**source, "state": "pending", "active": False}


@router.post(
    "/knowledge/{kb_id}/sources/file",
    status_code=202,
    dependencies=[Depends(_reject_oversized_body)],
)
async def add_source_file(
    kb_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    name: str | None = Form(None),
    current: dict = Depends(get_current_agent),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type {ext or '(none)'}. Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}",
        )
    data = await _read_capped(file)
    if not data:
        raise HTTPException(status_code=400, detail="File is empty")

    try:
        source = await add_file_source(
            current["id"], kb_id, file.filename or "file",
            data, file.content_type, name, enqueue_only=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    background_tasks.add_task(_run_ingestion, current["id"], kb_id, source)
    return source


async def _run_ingestion(agent_id: str, kb_id: str, source: dict) -> None:
    from app.services.knowledge import ingest_source
    try:
        await ingest_source(agent_id, kb_id, source)
    except Exception:
        pass  # ingest_source already logs and updates source state to "error"
