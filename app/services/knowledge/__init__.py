"""Knowledge base services.

Modules:
- chunking   — text → overlapping chunks
- markdown   — markdown.new client (web pages + files), SSRF guard
- embedding  — Gemini embeddings
- storage    — Supabase Storage for original files
- sources    — register text/url/file sources on a KB
- ingestion  — the pipeline: source → markdown → chunks → embeddings
"""
from .chunking import chunk_text
from .embedding import EmbeddingService
from .ingestion import ingest_source
from .sources import add_file_source, add_text_source, add_url_source
from .storage import remove_files
