from fastapi import APIRouter, Depends
from fastapi.requests import Request
from pydantic_ai.usage import UsageLimits
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai.settings import ModelSettings

from app.api.v1.deps import get_current_agent
from app.context import AgentContext
from app.services.agent.channel.agent import BaseChannelAgent
from app.services.agent.model import MODEL_API_KEY, resolve_model

router = APIRouter()

_PREVIEW_USER = "preview"


@router.post("/agent/preview/chat")
async def preview_chat(request: Request, current: dict = Depends(get_current_agent)):
    ctx = await AgentContext.build(current["id"], _PREVIEW_USER, channel="preview")

    deps = ctx.to_deps()

    base_tools = BaseChannelAgent.get_base_tools(ctx)
    wasm_tools = BaseChannelAgent._build_wasm_tools(ctx)
    capabilities = BaseChannelAgent.get_capabilities(ctx)

    return await VercelAIAdapter.dispatch_request(
        request,
        deps=deps,
        agent=BaseChannelAgent.agent,
        capabilities=capabilities or None,
        model_settings=ModelSettings(timeout=60),
        usage_limits=UsageLimits(request_limit=100),
        instructions=BaseChannelAgent.get_instructions(ctx),
        toolsets=[FunctionToolset([*base_tools, *wasm_tools])],
        model=resolve_model(ctx.model, ctx.secrets.get(MODEL_API_KEY, "")),
    )
