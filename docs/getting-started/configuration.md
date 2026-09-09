# Getting Started: Configuration

> For developers and operators configuring environment variables and platform parameters.

This document outlines the core configuration variables required to run Agent Builder, explaining their default values and operational significance.

## Minimal Required Configuration

To start the backend with basic capabilities, set these variables in `.env`:

| Variable | Type | Example / Default | Citation | Description |
|---|---|---|---|---|
| `ENVIRONMENT` | `string` | `"production"` (set `"development"` locally) | `app/config.py:12` | Environment mode; controls OpenAPI `/docs` exposure (`app/main.py:55-56`). |
| `PUBLIC_BASE_URL` | `string` | `"http://localhost:8000"` | `app/config.py:13` | Base URL used for callbacks and webhook links. |
| `SUPABASE_URL` | `string` | `""` | `app/config.py:23` | Supabase project REST/PostgreSQL API URL. |
| `SUPABASE_SERVICE_KEY` | `string` | `""` | `app/config.py:24` | Supabase service-role secret key (bypasses RLS). |
| `GROQ_API_KEY` | `string` | `""` | `app/config.py:28` | API key for Groq LLM inference and Whisper speech-to-text. |

## Optional & Integration Keys

| Variable | Default | Citation | Purpose |
|---|---|---|---|
| `DEFAULT_MODEL` | `"groq:openai/gpt-oss-120b"` | `app/config.py:27` | Default LLM model identifier. |
| `GROQ_STT_MODEL` | `"whisper-large-v3-turbo"` | `app/config.py:31` | Whisper model used to transcribe inbound voice notes. |
| `GEMINI_EMBED_KEY` | `""` | `app/config.py:29` | API key for generating text embeddings in knowledge bases. |
| `WAMCP_BASE_URL` | `"https://wapi.lintech.live/api"` | `app/config.py:34` | WhatsApp API endpoint (WaMCP bridge). |
| `COMPOSIO_API_KEY` | `""` | `app/config.py:37` | API key for third-party Composio tool execution. |
| `SCHEDULER_SECRET` | `""` | `app/config.py:42` | Shared secret header (`X-Scheduler-Secret`) for `/api/v1/scheduler/run`. |
| `SECRETS_ENCRYPTION_KEY` | `""` | `app/config.py:46` | Fernet key for encrypting tenant secrets at rest. |

## Generating Encryption Keys

To generate a valid Fernet encryption key for `SECRETS_ENCRYPTION_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

For the exhaustive list of runtime limits, timeouts, and cache configurations, see the [Configuration Reference](../reference/configuration.md).
