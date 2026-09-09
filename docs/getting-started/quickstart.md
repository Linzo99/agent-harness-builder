# Quickstart

> For developers launching Agent Builder locally for the first time.

This guide provides the minimal steps to configure, run, and verify the Agent Builder backend server in under 10 minutes.

## Prerequisites

Ensure you have completed the basic installation steps outlined in [Installation](installation.md), including `uv sync` and provisioning your Supabase project.

## 1. Configure Environment Variables

Create a `.env` file in the project root by copying the template:

```bash
cp .env.example .env
```

Set the minimal required parameters in `.env`:

```env
ENVIRONMENT=development
PUBLIC_BASE_URL=http://localhost:8000
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-supabase-service-role-key
GROQ_API_KEY=gsk_your_groq_api_key
```

For a detailed explanation of every configuration parameter, see [Configuration](configuration.md) and [Configuration Reference](../reference/configuration.md).

## 2. Start the Server

Run the development server with live reload:

```bash
uv run uvicorn app.main:app --reload --port 8000
```

When started, the application creates required directories (`settings.volumes_base_path`, `app/main.py:40`), initializes database clients (`app/main.py:39`), registers default channels (`WhatsAppChannel` and `WebChannel`, `app/main.py:36-37`), mounts the builder MCP server at `/mcp` (`app/main.py:77`), and starts listening on port 8000.

## 3. Verify Health

Check the health endpoint using `curl`:

```bash
curl http://localhost:8000/health
```

Expected response (`app/main.py:84-86`):

```json
{"status": "ok"}
```

In `ENVIRONMENT=development` mode, interactive OpenAPI documentation is automatically accessible in your browser at `http://localhost:8000/docs` (`app/main.py:55-56`).

## 4. Run the Test Suite

Execute the test suite to ensure all platform components pass local assertions:

```bash
uv run pytest tests/ -v
```
