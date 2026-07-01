"""Ingestion pipeline: source → markdown → chunks → embeddings → stored rows.

Idempotent per source — stale chunks are deleted before re-indexing, so the
same function serves first-time ingestion and the re-index endpoint.
"""
from __future__ import annotations

from app.utils.logger import get_logger

from .chunking import chunk_text
from .embedding import EmbeddingService
from .markdown import convert_file, fetch_url
from .storage import signed_url

logger = get_logger(__name__)


async def _index_chunks(
    agent_id: str,
    kb_id: str,
    source_uid: str,
    document_name: str,
    content: str,
    source_url: str | None = None,
) -> None:
    from app.services.database import KnowledgeService

    chunks = chunk_text(content)
    embeddings = await EmbeddingService.embed_documents(chunks)
    if len(embeddings) != len(chunks):
        raise RuntimeError(
            f"Embedding count mismatch: {len(chunks)} chunks but {len(embeddings)} embeddings"
        )
    await KnowledgeService.insert_chunks([
        {
            "agent_id":      agent_id,
            "kb_id":         kb_id,
            "source_uid":    source_uid,
            "document_name": document_name,
            "content":       chunk,
            "embedding":     embedding,
            "source_url":    source_url,
        }
        for chunk, embedding in zip(chunks, embeddings)
    ])


async def ingest_source(agent_id: str, kb_id: str, source: dict) -> None:
    """Index a single source, updating its state in the KB sources JSONB."""
    from app.services.database import KnowledgeService

    source_uid = source["uid"]
    source_type = source.get("type", "text")

    await KnowledgeService.set_source_state(kb_id, source_uid, "processing", False)
    # Remove stale chunks before re-indexing
    await KnowledgeService.delete_source_chunks(kb_id, source_uid)

    try:
        if source_type == "url":
            content = await fetch_url(source["url"])
            await _index_chunks(
                agent_id, kb_id, source_uid,
                document_name=source.get("name") or source["url"],
                content=content,
                source_url=source["url"],
            )
        elif source_type == "file":
            content = await convert_file(await signed_url(source["storage_path"]))
            await _index_chunks(
                agent_id, kb_id, source_uid,
                document_name=source.get("name") or source.get("filename", "File"),
                content=content,
            )
        else:
            await _index_chunks(
                agent_id, kb_id, source_uid,
                document_name=source.get("name", "Document"),
                content=source["content"],
            )
        await KnowledgeService.set_source_state(kb_id, source_uid, "complete", True)
        logger.info("source_indexed", kb_id=kb_id, source_uid=source_uid, type=source_type)
    except Exception as exc:
        await KnowledgeService.set_source_state(kb_id, source_uid, "error", False)
        logger.error("source_index_failed", kb_id=kb_id, source_uid=source_uid, error=str(exc))
        raise
