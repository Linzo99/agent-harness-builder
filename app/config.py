from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).parent.parent


class Settings(BaseSettings):

    # ───────────────────────────── Environment / platform ─────────────────────────────
    environment: str = "production"
    public_base_url: str = "http://localhost:8000"
    # Comma-separated allowed CORS origins; empty = allow all (no credentials)
    allowed_origins: list[str] = []

    # Paths (project-internal; override only for non-standard layouts)
    volumes_base_path: str = "./volumes"
    scripts_path: str = ""
    sdk_path: str = ""

    # ───────────────────────────── Supabase ─────────────────────────────
    supabase_url: str = ""
    supabase_service_key: str = ""   # service-role key (bypasses RLS)

    # ───────────────────────────── LLM / embeddings ─────────────────────────────
    default_model: str = "groq:openai/gpt-oss-120b"
    groq_api_key: str = ""
    google_api_key: str = ""
    gemini_embed_key: str = ""
    # Speech-to-text (incoming voice notes) — Groq Whisper
    groq_stt_model: str = "whisper-large-v3-turbo"

    # ───────────────────────────── WaMCP (WhatsApp api) ─────────────────────────────
    wamcp_api_key: str = ""
    wamcp_base_url: str = "https://wapi.lintech.live/api"
    # HMAC-SHA256 secret WaMCP signs inbound webhooks with (X-Signature-256
    # header, "sha256=" prefix). Empty = signature check skipped (dev only).
    wamcp_webhook_secret: str = ""

    # ───────────────────────────── Composio ─────────────────────────────
    composio_api_key: str = ""

    # ───────────────────────────── Security / signing ─────────────────────────────
    # Reserved scheduler endpoint — shared secret the Supabase pg_cron caller
    # presents in the X-Scheduler-Secret header. Empty = endpoint disabled.
    scheduler_secret: str = ""
    # Secrets at rest — Fernet key; generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Empty = secrets stored in plaintext (dev only).
    secrets_encryption_key: str = ""

    # ───────────────────────────── Timeouts (seconds) ─────────────────────────────
    agent_timeout: int = 60
    whatsapp_api_timeout: int = 30
    wasm_timeout: int = 30
    wasm_http_timeout: int = 15      # outbound HTTP from inside Wasm tools

    # ───────────────────────────── Wasm sandbox ─────────────────────────────
    wasm_max_workers: int = 4
    wasm_max_modules: int = 50

    # ───────────────────────────── Knowledge / RAG ─────────────────────────────
    knowledge_chunk_size: int = 1000
    knowledge_chunk_overlap: int = 200

    # ───────────────────────────── Caches ─────────────────────────────
    # Agent context cache: TTL in seconds, max entries (one per business account)
    agent_cache_ttl: int = 30
    agent_cache_max_size: int = 50
    # Workflow/skills cache: max agent entries (markdown bodies in memory)
    workflow_cache_max_size: int = 200
    # tools.json cache: small JSON, very cheap to keep
    tools_json_cache_max_size: int = 500

    # ───────────────────────────── Conversation behavior ─────────────────────────────
    # Conversation window (number of past messages to include)
    history_limit: int = 20
    # Minutes to pause the AI after the business owner sends a manual reply
    owner_pause_minutes: int = 10

    # ───────────────────────────── pydantic-settings ─────────────────────────────
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def _resolve_paths(self) -> "Settings":
        self.volumes_base_path = str(Path(self.volumes_base_path).resolve())
        if not self.scripts_path:
            self.scripts_path = str(_REPO_ROOT / "scripts")
        if not self.sdk_path:
            self.sdk_path = str(_REPO_ROOT / "tools_sdk" / "src" / "lib.rs")
        return self


settings = Settings()
