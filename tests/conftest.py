"""Session-wide fixtures shared by all tests."""
import os

import pytest

# Must be set before any pydantic-ai model is imported so the provider
# validation at Agent() construction time doesn't fail without real keys.
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("GOOGLE_API_KEY", "test-key")
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_KEY", "test-service-key")


@pytest.fixture(autouse=True)
def clear_agent_cache():
    """Reset the agent context TTL cache before each test so monkeypatches are not bypassed."""
    from app.context import AgentContext
    AgentContext._cache.clear()
    yield
    AgentContext._cache.clear()


@pytest.fixture(autouse=True)
def mock_event_log(monkeypatch):
    """EventService.log and UsageService.record are @ThreadHelper.background
    (fire-and-forget) — stub them so tests don't spawn background DB inserts.
    Mock with MagicMock, not AsyncMock."""
    from unittest.mock import MagicMock
    from app.services.database import EventService, UsageService
    monkeypatch.setattr(EventService, "log", MagicMock())
    monkeypatch.setattr(UsageService, "record", MagicMock())
