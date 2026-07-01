from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, HttpUrl

from app.api.v1.deps import get_current_agent
from app.context import AgentContext
from app.services.database import McpServerService

router = APIRouter()


class McpServerCreate(BaseModel):
    name: str
    description: str | None = None
    url: str
    auth_type: str = "none"
    auth_header: str | None = None
    auth_secret: str | None = None
    extra_headers: dict | None = None


class McpServerPatch(BaseModel):
    is_active: bool | None = None
    name: str | None = None
    description: str | None = None
    url: str | None = None
    auth_type: str | None = None
    auth_header: str | None = None
    auth_secret: str | None = None
    extra_headers: dict | None = None


@router.get("/agent/mcp-servers")
async def list_mcp_servers(current: dict = Depends(get_current_agent)) -> list[dict]:
    return await McpServerService.list(current["id"])


@router.post("/agent/mcp-servers", status_code=201)
async def create_mcp_server(
    body: McpServerCreate,
    current: dict = Depends(get_current_agent),
) -> dict:
    data = body.model_dump(exclude_none=True)
    server = await McpServerService.create(current["id"], data)
    if not server:
        raise HTTPException(status_code=400, detail="Failed to create MCP server")
    AgentContext.invalidate_cache(current["id"])
    return server


@router.patch("/agent/mcp-servers/{server_id}")
async def update_mcp_server(
    server_id: str,
    body: McpServerPatch,
    current: dict = Depends(get_current_agent),
) -> dict:
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=422, detail="No fields to update")
    server = await McpServerService.update(current["id"], server_id, updates)
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")
    AgentContext.invalidate_cache(current["id"])
    return server


@router.delete("/agent/mcp-servers/{server_id}", status_code=204)
async def delete_mcp_server(
    server_id: str,
    current: dict = Depends(get_current_agent),
) -> None:
    await McpServerService.delete(current["id"], server_id)
    AgentContext.invalidate_cache(current["id"])
