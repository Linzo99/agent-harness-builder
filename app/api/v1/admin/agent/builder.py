from fastapi.requests import Request
from fastapi import APIRouter, Depends

from pydantic_ai.usage import UsageLimits
from pydantic_ai.ui.vercel_ai import VercelAIAdapter

from app.api.v1.deps import get_current_agent
from app.services.agent.builder.agent import BuilderAgent

router = APIRouter()


@router.post("/agent/chat")
async def builder_chat(
    request: Request,
    current: dict = Depends(get_current_agent),
):
    # No auto-commit on completion: a commit must mean "tested and deliberately
    # shipped" (via build(commit_message=...)), or rollback semantics break.
    # Work-in-progress edits persist in the worktree between sessions.
    _, deps, capabilities = await BuilderAgent._prepare(
        current["id"],
        current["auth_user_id"]
    )

    model = await BuilderAgent.get_model(current["id"])

    return await VercelAIAdapter.dispatch_request(
        request,
        deps=deps,
        sdk_version=6,
        model=model,
        agent=BuilderAgent.agent,
        capabilities=capabilities,
        toolsets=BuilderAgent.get_toolsets(),
        usage_limits=UsageLimits(request_limit=200),
        instructions=BuilderAgent.get_instructions(current["id"]),
    )
