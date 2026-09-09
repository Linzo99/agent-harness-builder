# Contributing Guide

> For software engineers, contributors, and code reviewers working on Agent Builder.

This guide details local developer environment setup, testing standards, code conventions, and pull request expectations.

## Development Setup

### 1. Prerequisites
- Python 3.11+ (`pyproject.toml:7`)
- `uv` package manager (`README.md:79`)
- Rust toolchain with `wasm32-wasip1` target (`Dockerfile:28-30`)

### 2. Environment Initialization
```bash
git clone https://github.com/Linzo99/agent-builder.git
cd agent-builder
uv sync --extra dev
cp .env.example .env
```

### 3. Running the Server in Development
```bash
uv run uvicorn app.main:app --reload --port 8000
```
Interactive OpenAPI documentation will be accessible at `http://localhost:8000/docs` (`app/main.py:55-56`).

## Testing Standards

Run the complete test suite with `pytest`:

```bash
uv run pytest tests/ -v
```

### Key Test Suite Patterns

1. **Context Cache Invalidation**: `tests/conftest.py` automatically clears `AgentContext._cache` before and after every test execution (`CLAUDE.md:66`).
2. **Channel Registration**: `tests/conftest.py` pre-registers the test channel implementations.
3. **Background Tasks**: Methods decorated with `@ThreadHelper.background` (e.g. `MessageService.save`, `EventService.log`) execute asynchronously in separate threads (`CLAUDE.md:68`). In unit tests, mock them with `MagicMock` rather than `AsyncMock`.
4. **Webhook Handler Assertions**: `handle_event` methods return `None` (or pass-through responses for synchronous channels); assert against side effects or use `AsyncMock(return_value=None)` (`CLAUDE.md:67`).

## Code Standards & Conventions

- **Type Hints**: All Python functions must include type annotations (`from __future__ import annotations`).
- **Channel Architecture**: All new channel adapters must inherit from `BaseChannel` (`app/services/channels/base.py:30-87`) and remain stateless.
- **Wasm Sandboxing**: Tools must only use the guest SDK (`tools_sdk/src/lib.rs:1-163`) and write data only under `/workspace`.
- **Formatting**: Format code using `ruff` or standard Black/flake8 conventions before opening a pull request.
