from __future__ import annotations

import uuid as _uuid
from datetime import datetime, timezone

from ._client import get_client


class KnowledgeService:

    # ── knowledge bases ───────────────────────────────────────────────────────

    @classmethod
    async def list_bases(cls, agent_id: str) -> list[dict]:
        db = await get_client()
        res = await (
            db.table("agent_knowledge_bases")
            .select("id, name, description, sources, is_active, created_at")
            .eq("agent_id", agent_id)
            .order("created_at")
            .execute()
        )
        return res.data or []

    @classmethod
    async def get_base(cls, agent_id: str, kb_id: str) -> dict | None:
        db = await get_client()
        res = await (
            db.table("agent_knowledge_bases")
            .select("*")
            .eq("agent_id", agent_id)
            .eq("id", kb_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    @classmethod
    async def create_base(cls, agent_id: str, name: str, description: str | None = None) -> dict:
        db = await get_client()
        res = await (
            db.table("agent_knowledge_bases")
            .insert({"agent_id": agent_id, "name": name, "description": description})
            .execute()
        )
        return res.data[0]

    @classmethod
    async def delete_base(cls, agent_id: str, kb_id: str) -> None:
        db = await get_client()
        await (
            db.table("agent_knowledge_bases")
            .delete()
            .eq("agent_id", agent_id)
            .eq("id", kb_id)
            .execute()
        )

    @classmethod
    async def _update_sources(cls, kb_id: str, sources: list[dict]) -> None:
        db = await get_client()
        await (
            db.table("agent_knowledge_bases")
            .update({"sources": sources, "updated_at": datetime.now(timezone.utc).isoformat()})
            .eq("id", kb_id)
            .execute()
        )

    @classmethod
    async def set_source_state(cls, kb_id: str, source_uid: str, state: str, active: bool) -> None:
        kb = await get_client()
        res = await kb.table("agent_knowledge_bases").select("sources").eq("id", kb_id).limit(1).execute()
        if not res.data:
            return
        sources = res.data[0].get("sources") or []
        for src in sources:
            if src.get("uid") == source_uid:
                src["state"] = state
                src["active"] = active
                break
        await cls._update_sources(kb_id, sources)

    # ── chunks ────────────────────────────────────────────────────────────────

    @classmethod
    async def delete_source(cls, agent_id: str, kb_id: str, source_uid: str) -> dict | None:
        """Remove a source and its chunks; returns the removed source (for storage cleanup)."""
        kb = await get_client()
        res = await kb.table("agent_knowledge_bases").select("sources").eq("agent_id", agent_id).eq("id", kb_id).limit(1).execute()
        if not res.data:
            return None
        all_sources = res.data[0].get("sources") or []
        removed = next((s for s in all_sources if s.get("uid") == source_uid), None)
        sources = [s for s in all_sources if s.get("uid") != source_uid]
        await cls._update_sources(kb_id, sources)
        await cls.delete_source_chunks(kb_id, source_uid)
        return removed

    @classmethod
    async def set_source_active(cls, agent_id: str, kb_id: str, source_uid: str, active: bool) -> dict | None:
        db = await get_client()
        res = await db.table("agent_knowledge_bases").select("sources").eq("agent_id", agent_id).eq("id", kb_id).limit(1).execute()
        if not res.data:
            return None
        sources = res.data[0].get("sources") or []
        found = False
        for src in sources:
            if src.get("uid") == source_uid:
                src["active"] = active
                found = True
                break
        if not found:
            return None
        await cls._update_sources(kb_id, sources)
        return await cls.get_base(agent_id, kb_id)

    @classmethod
    async def set_active(cls, agent_id: str, kb_id: str, is_active: bool) -> dict | None:
        db = await get_client()
        res = await (
            db.table("agent_knowledge_bases")
            .update({"is_active": is_active})
            .eq("agent_id", agent_id)
            .eq("id", kb_id)
            .execute()
        )
        return res.data[0] if res.data else None

    @classmethod
    async def insert_chunks(cls, rows: list[dict]) -> None:
        db = await get_client()
        await db.table("agent_knowledge_chunks").insert(rows).execute()

    @classmethod
    async def delete_source_chunks(cls, kb_id: str, source_uid: str) -> None:
        db = await get_client()
        await (
            db.table("agent_knowledge_chunks")
            .delete()
            .eq("kb_id", kb_id)
            .eq("source_uid", source_uid)
            .execute()
        )

    @classmethod
    async def search(
        cls,
        agent_id: str,
        query_embedding: list[float],
        limit: int = 5,
        threshold: float = 0.5,
    ) -> list[dict]:
        db = await get_client()
        res = await db.rpc("match_knowledge", {
            "query_embedding": query_embedding,
            "match_agent_id":  agent_id,
            "match_count":     limit,
            "match_threshold": threshold,
        }).execute()
        return res.data or []
