# Deployment

> For site reliability engineers and DevOps deploying Agent Builder in production.

This guide outlines containerized deployment using Docker, environment configuration, volume mounts, and process lifecycles.

## Container Build Architecture

The production Docker image (`Dockerfile:1-70`) bundles both the Python execution runtime and the Rust toolchain:

| Layer | Component | Citation | Description |
|---|---|---|---|
| Base OS & Runtime | Python 3.12-slim | `Dockerfile:11` | Minimal base environment with `curl`, `git`, and `build-essential`. |
| Package Manager | `uv` | `Dockerfile:22` | Installs pinned Python dependencies from `uv.lock`. |
| Rust WASI Toolchain | `rustup` + `wasm32-wasip1` | `Dockerfile:28-30` | Allows runtime compilation of tenant tools by the builder agent. |
| C Toolchain for WASI | `wasi-sdk-33` | `Dockerfile:35-42` | Enables compilation of C-FFI crates (e.g. SQLite) to `wasm32-wasip1`. |
| Tool SDK Prewarm | `tools_sdk` release build | `Dockerfile:58-60` | Pre-downloads dependencies so customer builds need no runtime network access. |

## Running with Docker Compose

Create a `docker-compose.yml` file (modeled after `docker-compose.local.yml:1-16`):

```yaml
version: '3.8'

services:
  agent-builder:
    build: .
    ports:
      - "8000:8000"
    environment:
      - ENVIRONMENT=production
      - PUBLIC_BASE_URL=https://api.yourdomain.com
      - SUPABASE_URL=https://your-project.supabase.co
      - SUPABASE_SERVICE_KEY=your-supabase-service-key
      - GROQ_API_KEY=your-groq-key
      - SCHEDULER_SECRET=your-scheduler-secret
      - SECRETS_ENCRYPTION_KEY=your-fernet-key
    volumes:
      - agent_volumes:/app/volumes
    restart: unless-stopped

volumes:
  agent_volumes:
```

## Health Checks and Readiness

The server exposes `GET /health` (`app/main.py:84-86`):

```bash
curl http://localhost:8000/health
```

Expected output: `{"status": "ok"}`. Configure load balancer health checks to poll this route.
