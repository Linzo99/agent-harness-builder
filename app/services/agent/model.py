"""Per-agent model selection.

An agent stores a `model` id (e.g. "openai:gpt-5"); the matching provider key
is stored as MODEL_API_KEY in agent_secrets. An empty/absent model — or a missing
key — falls back to the free platform model (gpt-oss on the platform's Groq key).
"""
from __future__ import annotations

from typing import Any

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

MODEL_API_KEY = "MODEL_API_KEY"

CATALOG: list[dict[str, Any]] = [
    {"id": "gpt-oss", "label": "gpt-oss 120B", "provider": "Free", "free": True},
    {"id": "openai-chat:gpt-5.6", "label": "GPT-5.6", "provider": "OpenAI", "free": False},
    {"id": "openai-chat:gpt-5.5", "label": "GPT-5.5", "provider": "OpenAI", "free": False},
    {"id": "anthropic:claude-opus-5", "label": "Claude Opus 5", "provider": "Anthropic", "free": False},
    {"id": "anthropic:claude-sonnet-5", "label": "Claude Sonnet 5", "provider": "Anthropic", "free": False},
    {"id": "google:gemini-3.1-pro", "label": "Gemini 3.1 Pro", "provider": "Google", "free": False},
    {"id": "google:gemini-3.6-flash", "label": "Gemini 3.6 Flash", "provider": "Google", "free": False},
]

_BY_ID = {m["id"]: m for m in CATALOG}


def is_free(model_id: str | None) -> bool:
    m = _BY_ID.get(model_id or "")
    return m is None or bool(m["free"])


def resolve_model(model_id: str | None, api_key: str) -> Any:
    """Return a pydantic-ai model for a run.

    Free model, or a paid model with no key → the platform default (a "provider:model"
    string pydantic-ai resolves with the platform's own env credentials). A paid model
    with a key → let pydantic-ai infer the provider from the id's prefix, injecting the
    user's key via the provider factory.
    """
    if is_free(model_id):
        return settings.default_model

    if not api_key:
        logger.warning("model_missing_key", model=model_id)
        return settings.default_model

    from pydantic_ai.models import infer_model
    from pydantic_ai.providers import infer_provider_class

    return infer_model(
        model_id,
        provider_factory=lambda name: infer_provider_class(name)(api_key=api_key),
    )
