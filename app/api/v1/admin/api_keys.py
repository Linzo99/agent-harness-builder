from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.v1.deps import get_auth_user
from app.services.database import ApiKeyService

router = APIRouter()


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)


@router.get("/api-keys")
async def list_api_keys(user: dict = Depends(get_auth_user)) -> list[dict]:
    return await ApiKeyService.list(user["sub"])


@router.post("/api-keys", status_code=201)
async def create_api_key(
    body: ApiKeyCreate,
    user: dict = Depends(get_auth_user),
) -> dict:
    """The full key is only included in this response — store it now."""
    return await ApiKeyService.create(user["sub"], body.name)


@router.delete("/api-keys/{key_id}", status_code=204)
async def delete_api_key(
    key_id: str,
    user: dict = Depends(get_auth_user),
) -> None:
    await ApiKeyService.delete(user["sub"], key_id)
