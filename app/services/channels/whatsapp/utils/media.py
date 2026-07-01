"""Media I/O for inbound messages — download from WaMCP, transcribe voice notes."""
from __future__ import annotations

from io import BytesIO

from app.utils.logger import get_logger

logger = get_logger(__name__)


class MediaHelper:
    """Download media from WaMCP."""

    @classmethod
    async def download_media(cls, media_id: str, client_id: str) -> bytes:
        from .client import WhatsappClient

        async with WhatsappClient._get_client().stream("POST", "/media/download", json={
            "client_id": client_id,
            "media_id": media_id,
        }) as response:
            response.raise_for_status()
            buf = BytesIO()
            async for chunk in response.aiter_bytes():
                buf.write(chunk)
            return buf.getvalue()


class STTClient:
    """Speech-to-text for incoming voice notes — Groq Whisper."""

    _client = None

    @classmethod
    def _get_client(cls):
        if cls._client is None:
            from groq import AsyncGroq
            from app.config import settings
            cls._client = AsyncGroq(api_key=settings.groq_api_key)
        return cls._client

    @classmethod
    async def transcribe(cls, audio: bytes, language: str | None = None) -> str:
        """Transcribe an audio voice note to text."""
        from app.config import settings
        result = await cls._get_client().audio.transcriptions.create(
            file=("audio.ogg", audio),   # WhatsApp voice notes are OGG/Opus
            model=settings.groq_stt_model,
            language=language,
        )
        return (result.text or "").strip()
