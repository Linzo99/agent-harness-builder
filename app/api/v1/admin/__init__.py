from fastapi import APIRouter

from .agent import router as agent_router
from .agent.builder import router as builder_router
from .agent.preview import router as preview_router
from .agent.whatsapp import router as whatsapp_router
from .agent.stats import router as stats_router
from .secrets import router as secrets_router
from .conversations import router as conversations_router
from .knowledge import router as knowledge_router
from .workflows import router as workflows_router
from .versions import router as versions_router
from .mcp_servers import router as mcp_servers_router
from .scheduled import router as scheduled_router
from .api_keys import router as api_keys_router

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

# /api/v1/admin/agent/...
router.include_router(agent_router)
router.include_router(builder_router)
router.include_router(preview_router)
router.include_router(whatsapp_router)
router.include_router(stats_router)
router.include_router(secrets_router)
router.include_router(conversations_router)
router.include_router(workflows_router)
router.include_router(versions_router)
router.include_router(mcp_servers_router)
router.include_router(scheduled_router)

# /api/v1/admin/api-keys/... (user-scoped, no X-Agent-Id)
router.include_router(api_keys_router)

# /api/v1/admin/knowledge/...
router.include_router(knowledge_router)
