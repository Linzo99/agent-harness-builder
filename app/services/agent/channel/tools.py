from __future__ import annotations

from pydantic_ai import RunContext

from app.services.database import KnowledgeService
from app.services.knowledge import EmbeddingService
from app.types.agent import AgentDeps


async def search_knowledge(ctx: RunContext[AgentDeps], query: str) -> str:
    """Search the business knowledge base for information relevant to the query.
    Use this before answering any question that may be covered by the business's documents.
    """
    embedding = await EmbeddingService.embed_query(query)
    results = await KnowledgeService.search(ctx.deps.agent_id, embedding)
    if not results:
        return "No relevant information found in the knowledge base."
    return "\n\n---\n\n".join(
        f"[{r['document_name']}]\n{r['content']}" for r in results
    )
