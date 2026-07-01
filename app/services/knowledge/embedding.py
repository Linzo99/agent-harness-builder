from __future__ import annotations

import asyncio

from google import genai
from google.genai import types

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

_client: genai.Client | None = None
_EMBED_MODEL = "models/gemini-embedding-2"
_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 1.0  # seconds


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_embed_key)
    return _client


async def _embed(texts: list[str], task_type: str) -> list[list[float]]:
    client = _get_client()
    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            res = await client.aio.models.embed_content(
                model=_EMBED_MODEL,
                contents=texts,
                config=types.EmbedContentConfig(task_type=task_type),
            )
            return [e.values for e in res.embeddings]
        except Exception as exc:
            last_exc = exc
            if attempt < _MAX_RETRIES - 1:
                delay = _RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning("embedding_retry", attempt=attempt + 1, delay=delay, error=str(exc))
                await asyncio.sleep(delay)
    raise RuntimeError(f"Embedding failed after {_MAX_RETRIES} attempts") from last_exc


class EmbeddingService:

    @classmethod
    async def embed_query(cls, text: str) -> list[float]:
        return (await _embed([text], "RETRIEVAL_QUERY"))[0]

    @classmethod
    async def embed_document(cls, text: str) -> list[float]:
        return (await _embed([text], "RETRIEVAL_DOCUMENT"))[0]

    @classmethod
    async def embed_documents(cls, texts: list[str]) -> list[list[float]]:
        """Embed document chunks one request per text, with bounded concurrency.

        gemini-embedding-2 returns a single embedding regardless of how many
        contents are sent in one call, so batching must happen client-side.
        """
        sem = asyncio.Semaphore(8)

        async def one(text: str) -> list[float]:
            async with sem:
                return (await _embed([text], "RETRIEVAL_DOCUMENT"))[0]

        return list(await asyncio.gather(*(one(t) for t in texts)))
