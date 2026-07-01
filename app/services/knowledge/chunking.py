"""Split text into overlapping chunks for embedding.

Splits on the most structural separator available (headings, paragraphs,
sentences…), recursing to finer separators only when a piece still exceeds
the chunk size.
"""
from __future__ import annotations

from app.config import settings

_SEPARATORS = ["\n# ", "\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""]


def _split(text: str, seps: list[str]) -> list[str]:
    chunk_size = settings.knowledge_chunk_size
    if not seps or len(text) <= chunk_size:
        return [text] if text.strip() else []
    sep = seps[0]
    parts = text.split(sep) if sep else list(text)
    chunks, current = [], ""
    for part in parts:
        candidate = current + (sep if current else "") + part
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current.strip():
                chunks.extend(_split(current, seps[1:]) if len(current) > chunk_size else [current])
            current = part
    if current.strip():
        chunks.extend(_split(current, seps[1:]) if len(current) > chunk_size else [current])
    return chunks


def chunk_text(text: str) -> list[str]:
    raw = _split(text, _SEPARATORS)
    overlap = settings.knowledge_chunk_overlap
    if overlap <= 0 or len(raw) <= 1:
        return raw
    result = [raw[0]]
    for chunk in raw[1:]:
        result.append(result[-1][-overlap:] + chunk)
    return result
