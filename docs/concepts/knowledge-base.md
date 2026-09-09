# Knowledge Base & RAG

> For AI engineers and developers configuring retrieval-augmented generation (RAG).

The Knowledge Base subsystem enables agents to ground their responses in proprietary business documents using semantic vector search powered by PostgreSQL `pgvector`.

## Ingestion & Retrieval Pipeline

```mermaid
flowchart LR
    subgraph Ingestion["Document Ingestion"]
        A[Raw Sources: Text / URL / File] --> B[Text Chunking]
        B -->|Chunk size 1000, Overlap 200| C[Gemini Embeddings API]
        C -->|3072-dim Vector| D[(agent_knowledge_chunks)]
    end

    subgraph Retrieval["Query Retrieval"]
        E[User Message] --> F[Embed Query]
        F --> G[pgvector Cosine Search]
        D --> G
        G -->|Top-K Chunks| H[Base Tools Context]
        H --> I[LLM Generation]
    end
```

## Storage & Chunking Parameters

| Parameter | Default Value | Citation | Description |
|---|---|---|---|
| Vector Dimension | `3072` | `supabase/01_tables.sql:64` | Embedding vector length stored in `agent_knowledge_chunks.embedding`. |
| Chunk Size | `1000` chars | `app/config.py:58` | Target character length for document text chunking. |
| Chunk Overlap | `200` chars | `app/config.py:59` | Character overlap between consecutive chunks to preserve contextual continuity. |
| Embedding Provider | Gemini API | `app/config.py:29` | Generates dense embeddings using `settings.gemini_embed_key`. |

## Database Schema Structure

1. **`agent_knowledge_bases`** (`supabase/01_tables.sql:47-56`):
   - Stores knowledge base metadata, active status (`is_active`), and source file references.
2. **`agent_knowledge_chunks`** (`supabase/01_tables.sql:58-69`):
   - Stores individual chunk text along with its corresponding 3072-dimensional vector embedding (`embedding`), linked by `agent_id` and `kb_id`.

## Ingestion Sources

The ingestion engine supports three primary source types (`app/api/v1/admin/knowledge.py:127-185`):
- **Raw Text**: Ingested directly via `POST /api/v1/admin/knowledge/{kb_id}/sources/text`.
- **Web URLs**: Scraped and parsed via `POST /api/v1/admin/knowledge/{kb_id}/sources/url`.
- **File Uploads**: PDFs, Markdown, and text files uploaded via `POST /api/v1/admin/knowledge/{kb_id}/sources/file`.
