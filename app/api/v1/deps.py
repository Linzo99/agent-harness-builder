"""FastAPI dependencies shared across routes."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services.database import AgentService
from app.services.database._client import get_client

_bearer = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require(condition: bool, status_code: int, detail: str) -> None:
    if not condition:
        raise HTTPException(status_code=status_code, detail=detail)


# ---------------------------------------------------------------------------
# Supabase auth
# ---------------------------------------------------------------------------

async def get_supabase_user(
    credentials: HTTPAuthorizationCredentials | None,
) -> dict:
    """Validate a Supabase JWT and return the user."""
    _require(credentials is not None, status.HTTP_401_UNAUTHORIZED, "Missing Authorization header")

    db = await get_client()
    try:
        user_response = await db.auth.get_user(credentials.credentials)
        if not user_response or not user_response.user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
        return {"sub": str(user_response.user.id), "email": user_response.user.email}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")


async def get_auth_user(
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Authenticated Supabase user — for routes that exist before any agent does."""
    return await get_supabase_user(credentials)


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------

async def get_current_agent(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
) -> dict:
    """Resolve the current agent/customer from request context."""
    supabase_user = await get_supabase_user(credentials)
    auth_user_id: str = supabase_user["sub"]

    agent_id = request.headers.get("x-agent-id")
    _require(bool(agent_id), status.HTTP_400_BAD_REQUEST, "Missing X-Agent-Id header")

    agent = await AgentService.get_by_id_for_owner(agent_id, auth_user_id)
    _require(agent is not None, status.HTTP_403_FORBIDDEN, "Forbidden")

    return agent


# Convenience alias for route signatures
CurrentAgent = Annotated[dict, Depends(get_current_agent)]
