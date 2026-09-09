from __future__ import annotations

from ._client import get_client, _one


class WorkflowStateService:
    """Per-conversation guided-flow checkpoint, keyed (agent_id, user_phone).

    Holds the active workflow, its current step, and a free-form data bag so the
    agent can resume a multi-step flow without re-deriving it from the transcript.
    One active flow per conversation (upsert on the composite key).
    """

    @classmethod
    async def get(cls, agent_id: str, user_phone: str) -> dict | None:
        db = await get_client()
        res = await (
            db.table("agent_workflow_state")
            .select("workflow, step, data")
            .eq("agent_id", agent_id)
            .eq("user_phone", user_phone)
            .limit(1)
            .execute()
        )
        return _one(res)

    @classmethod
    async def set(
        cls, agent_id: str, user_phone: str, workflow: str, step: str, data: dict
    ) -> None:
        db = await get_client()
        await (
            db.table("agent_workflow_state")
            .upsert({
                "agent_id":   agent_id,
                "user_phone": user_phone,
                "workflow":   workflow,
                "step":       step,
                "data":       data or {},
                "updated_at": "now()",
            })
            .execute()
        )

    @classmethod
    async def clear(cls, agent_id: str, user_phone: str) -> None:
        db = await get_client()
        await (
            db.table("agent_workflow_state")
            .delete()
            .eq("agent_id", agent_id)
            .eq("user_phone", user_phone)
            .execute()
        )
