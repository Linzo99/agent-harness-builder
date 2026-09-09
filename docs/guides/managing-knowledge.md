# Managing Knowledge Bases

> For administrators and developers managing proprietary documentation for agent RAG retrieval.

This guide provides instructions for creating knowledge bases, ingesting raw text, web URLs, and document files, and re-indexing sources for vector similarity search.

## Goal
Create an active knowledge base, upload documentation, and verify semantic search capabilities.

## Prerequisites
- Valid Supabase administrative JWT (`app/api/v1/deps.py:28-44`).
- Configured `GEMINI_EMBED_KEY` in platform environment (`app/config.py:29`).
- Target Agent ID passed in the `X-Agent-Id` header.

## 1. Create a Knowledge Base

Send a `POST` request to `/api/v1/admin/knowledge` (`app/api/v1/admin/knowledge.py:71`):

```bash
curl -X POST "http://localhost:8000/api/v1/admin/knowledge" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Product Documentation",
    "description": "Store policies, return procedures, and product specs."
  }'
```

Returns `201 Created` with the new knowledge base record (`kb_id`).

## 2. Ingesting Documents

Document ingestion runs asynchronously in the background and returns `202 Accepted` (`app/api/v1/admin/knowledge.py:127-185`).

### A. Ingest Raw Text
```bash
curl -X POST "http://localhost:8000/api/v1/admin/knowledge/<KB_ID>/sources/text" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Return Policy",
    "content": "Customers can return items within 30 days of delivery with original receipt."
  }'
```

### B. Ingest Web URL
```bash
curl -X POST "http://localhost:8000/api/v1/admin/knowledge/<KB_ID>/sources/url" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Pricing Page",
    "url": "https://example.com/pricing"
  }'
```

### C. Ingest Document Files (PDF, Markdown, TXT)
```bash
curl -X POST "http://localhost:8000/api/v1/admin/knowledge/<KB_ID>/sources/file" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>" \
  -F "file=@/path/to/manual.pdf"
```

## 3. Re-indexing Sources

To regenerate vector embeddings for an updated document source (`app/api/v1/admin/knowledge.py:158`):

```bash
curl -X POST "http://localhost:8000/api/v1/admin/knowledge/<KB_ID>/sources/<SOURCE_UID>/reindex" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

Returns `202 Accepted`.

## 4. Deleting Sources

To remove a specific source and its associated embedding chunks (`app/api/v1/admin/knowledge.py:116`):

```bash
curl -X DELETE "http://localhost:8000/api/v1/admin/knowledge/<KB_ID>/sources/<SOURCE_UID>" \
  -H "Authorization: Bearer <SUPABASE_JWT>" \
  -H "X-Agent-Id: <AGENT_ID>"
```

Returns `204 No Content`.

## Troubleshooting

- **202 Accepted returned, but chunks missing**: Verify that `GEMINI_EMBED_KEY` is correctly set and has active API quota (`app/config.py:29`).
- **404 Not Found**: Ensure `kb_id` belongs to the agent specified in `X-Agent-Id` (`app/api/v1/admin/knowledge.py:75`).
