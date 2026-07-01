from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from app.utils.thread_helper import ThreadHelper

from ._client import get_client

_KEY_PREFIX = "agk_"


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class ApiKeyService:

    @classmethod
    async def create(cls, auth_user_id: str, name: str) -> dict:
        """Generate a key and store its hash. The plaintext is returned once."""
        key = _KEY_PREFIX + secrets.token_hex(24)
        db = await get_client()
        res = await (
            db.table("user_api_keys")
            .insert({
                "auth_user_id": auth_user_id,
                "name": name,
                "key_hash": _hash(key),
                "prefix": key[:12],
            })
            .execute()
        )
        row = res.data[0]
        return {
            "id": row["id"],
            "name": row["name"],
            "prefix": row["prefix"],
            "created_at": row["created_at"],
            "key": key,
        }

    @classmethod
    async def list(cls, auth_user_id: str) -> list[dict]:
        db = await get_client()
        res = await (
            db.table("user_api_keys")
            .select("id, name, prefix, created_at, last_used_at")
            .eq("auth_user_id", auth_user_id)
            .order("created_at")
            .execute()
        )
        return res.data or []

    @classmethod
    async def delete(cls, auth_user_id: str, key_id: str) -> None:
        db = await get_client()
        await (
            db.table("user_api_keys")
            .delete()
            .eq("auth_user_id", auth_user_id)
            .eq("id", key_id)
            .execute()
        )

    @classmethod
    async def resolve(cls, key: str) -> str | None:
        """Return the owning auth_user_id for a plaintext key, or None."""
        if not key.startswith(_KEY_PREFIX):
            return None
        db = await get_client()
        res = await (
            db.table("user_api_keys")
            .select("id, auth_user_id")
            .eq("key_hash", _hash(key))
            .limit(1)
            .execute()
        )
        if not res.data:
            return None
        cls._touch(res.data[0]["id"])
        return res.data[0]["auth_user_id"]

    @classmethod
    @ThreadHelper.background
    async def _touch(cls, key_id: str) -> None:
        try:
            db = await get_client()
            await (
                db.table("user_api_keys")
                .update({"last_used_at": datetime.now(timezone.utc).isoformat()})
                .eq("id", key_id)
                .execute()
            )
        except Exception:
            pass
