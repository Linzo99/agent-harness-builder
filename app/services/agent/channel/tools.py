from __future__ import annotations

from typing import Any

from pydantic_ai import RunContext

from app.services.database import KnowledgeService, WorkflowStateService
from app.services.knowledge import EmbeddingService
from app.types.agent import AgentDeps


async def set_workflow_status(
    ctx: RunContext[AgentDeps],
    workflow: str,
    step: str,
    data: dict[str, Any] | None = None,
) -> str:
    """Checkpoint the current guided-flow progress so you can resume later.

    Call this whenever you start a multi-step flow and each time you advance a step,
    so the next turn knows exactly where the user is. Pass the FULL data bag every
    time (it replaces the stored one): collected inputs, computed values, and flags
    the flow needs to continue.

    workflow: the flow's name (e.g. "book-appointment").
    step: a short label for where the user now is (e.g. "awaiting_phone", "confirming").
    data: everything gathered so far, e.g. {"name": "John", "date": "2026-08-10"}.
    """
    await WorkflowStateService.set(
        ctx.deps.agent_id, ctx.deps.sender, workflow, step, data or {}
    )
    return "Workflow status saved."


async def clear_workflow_status(ctx: RunContext[AgentDeps]) -> str:
    """Clear the active workflow checkpoint. Call this when a flow completes or the
    user abandons it, so later turns don't try to resume a finished flow."""
    await WorkflowStateService.clear(ctx.deps.agent_id, ctx.deps.sender)
    return "Workflow status cleared."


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
