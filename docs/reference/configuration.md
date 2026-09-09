# Configuration Reference

> For platform operators, DevOps engineers, and developers configuring Agent Builder.

This page provides an exhaustive list of configuration environment variables, types, defaults, and operational citations.

## Environment Variables

| Variable | Type | Default Value | Citation | Description |
|---|---|---|---|---|
| `ENVIRONMENT` | `string` | `"production"` | `app/config.py:12` | Runtime environment name. When set to `"development"`, OpenAPI `/docs` is exposed (`app/main.py:55-56`). |
| `PUBLIC_BASE_URL` | `string` | `"http://localhost:8000"` | `app/config.py:13` | Public base URL used for callbacks and webhook links. |
| `ALLOWED_ORIGINS` | `list[string]` | `[]` | `app/config.py:15` | Comma-separated list of allowed CORS origins. Empty list allows wildcard access (`app/main.py:70-75`). |
| `VOLUMES_BASE_PATH` | `string` | `"./volumes"` | `app/config.py:18` | Base directory path for tenant crates, workspaces, and workflows. |
| `SCRIPTS_PATH` | `string` | `"<root>/scripts"` | `app/config.py:19, 83` | Path to build and backup shell scripts. |
| `SDK_PATH` | `string` | `"<root>/tools_sdk/src/lib.rs"` | `app/config.py:20, 85` | Path to the guest Rust tools SDK source. |
| `SUPABASE_URL` | `string` | `""` | `app/config.py:23` | Supabase project REST and PostgreSQL URL. |
| `SUPABASE_SERVICE_KEY` | `string` | `""` | `app/config.py:24` | Supabase service-role key with privileges to bypass RLS. |
| `DEFAULT_MODEL` | `string` | `"groq:openai/gpt-oss-120b"` | `app/config.py:27` | Default LLM model identifier for conversation processing. |
| `GROQ_API_KEY` | `string` | `""` | `app/config.py:28` | Authentication key for Groq inference and Whisper STT. |
| `GEMINI_EMBED_KEY` | `string` | `""` | `app/config.py:29` | Authentication key for Gemini embedding generation. |
| `GROQ_STT_MODEL` | `string` | `"whisper-large-v3-turbo"` | `app/config.py:31` | Groq Whisper speech-to-text model for incoming audio notes. |
| `WAMCP_BASE_URL` | `string` | `"https://wapi.lintech.live/api"` | `app/config.py:34` | Base endpoint for WhatsApp API operations via WaMCP. |
| `COMPOSIO_API_KEY` | `string` | `""` | `app/config.py:37` | Authentication key for Composio integration engine. |
| `SCHEDULER_SECRET` | `string` | `""` | `app/config.py:42` | Shared secret header (`X-Scheduler-Secret`) required by `/api/v1/scheduler/run`. |
| `SECRETS_ENCRYPTION_KEY` | `string` | `""` | `app/config.py:46` | Fernet key for encrypting tenant secrets in the database. Empty stores plaintext (dev only). |
| `WHATSAPP_API_TIMEOUT` | `integer` | `30` seconds | `app/config.py:49` | Timeout for outbound WhatsApp API HTTP calls. |
| `WASM_TIMEOUT` | `integer` | `30` seconds | `app/config.py:50` | Maximum execution time for sandboxed Wasm tool runs. |
| `WASM_HTTP_TIMEOUT` | `integer` | `15` seconds | `app/config.py:51` | Timeout for outbound HTTP calls made via the `host_http` bridge inside Wasm. |
| `WASM_MAX_WORKERS` | `integer` | `4` threads | `app/config.py:54` | Thread pool worker count for Wasm sandbox execution. |
| `WASM_MAX_MODULES` | `integer` | `50` modules | `app/config.py:55` | Maximum compiled Wasm modules kept in LRU memory cache. |
| `KNOWLEDGE_CHUNK_SIZE` | `integer` | `1000` chars | `app/config.py:58` | Character size target for document text chunking. |
| `KNOWLEDGE_CHUNK_OVERLAP` | `integer` | `200` chars | `app/config.py:59` | Overlapping character count between adjacent chunks. |
| `AGENT_CACHE_TTL` | `integer` | `30` seconds | `app/config.py:63` | Time-to-live for loaded agent configuration/secrets cache. |
| `AGENT_CACHE_MAX_SIZE` | `integer` | `50` entries | `app/config.py:64` | Maximum agent contexts retained in TTL cache. |
| `WORKFLOW_CACHE_MAX_SIZE` | `integer` | `200` entries | `app/config.py:66` | Maximum parsed workflow skill files held in memory. |
| `TOOLS_JSON_CACHE_MAX_SIZE` | `integer` | `500` entries | `app/config.py:68` | Maximum parsed `tools.json` schemas cached in memory. |
| `HISTORY_LIMIT` | `integer` | `20` messages | `app/config.py:72` | Number of previous transcript messages passed to LLM. |
| `OWNER_PAUSE_MINUTES` | `integer` | `10` minutes | `app/config.py:74` | Duration to pause AI processing following an owner manual reply. |
