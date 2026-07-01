from __future__ import annotations

import re
from pathlib import Path

import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.v1.deps import get_current_agent
from app.config import settings
from app.utils.agent.build import (
    agent_dir,
    commit_if_dirty,
    deployed_workflows_dir,
    run_build,
    source_workflows_dir,
)
from app.utils.agent.skills import _workflow_cache

router = APIRouter()

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = Field(..., min_length=1, max_length=300)
    body: str = Field(..., min_length=1)


class WorkflowUpdate(BaseModel):
    description: str | None = Field(None, max_length=300)
    body: str | None = None


def _parse(path: Path) -> dict:
    _, frontmatter, body = path.read_text().split("---", 2)
    meta = yaml.safe_load(frontmatter)
    return {
        "name": path.stem,
        "description": meta.get("description", ""),
        "body": body.strip(),
    }


def _write(path: Path, name: str, description: str, body: str) -> None:
    path.write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n{body.strip()}\n"
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/agent/workflows")
async def list_workflows(current: dict = Depends(get_current_agent)) -> list[dict]:
    result = []
    for path in sorted(source_workflows_dir(current["id"]).glob("*.md")):
        try:
            result.append(_parse(path))
        except Exception:
            pass
    return result


@router.post("/agent/workflows", status_code=201)
async def create_workflow(
    body: WorkflowCreate,
    current: dict = Depends(get_current_agent),
) -> dict:
    slug = body.name.lower().replace(" ", "-")
    if not _SLUG_RE.match(slug):
        raise HTTPException(400, "Name must be lowercase letters, digits, and hyphens only")

    path = source_workflows_dir(current["id"]) / f"{slug}.md"
    if path.exists():
        raise HTTPException(409, f"Skill {slug!r} already exists")

    _write(path, slug, body.description, body.body)
    commit_if_dirty(agent_dir(current["id"]), f"skill: add {slug}")
    # message triggers the promote path — commit itself already happened above
    await run_build(current["id"], f"skill: add {slug}")
    _workflow_cache.pop(current["id"], None)
    return _parse(path)


@router.patch("/agent/workflows/{name}")
async def update_workflow(
    name: str,
    update: WorkflowUpdate,
    current: dict = Depends(get_current_agent),
) -> dict:
    path = source_workflows_dir(current["id"]) / f"{name}.md"
    if not path.exists():
        raise HTTPException(404, f"Skill {name!r} not found")

    existing = _parse(path)
    _write(
        path,
        name,
        update.description if update.description is not None else existing["description"],
        update.body if update.body is not None else existing["body"],
    )
    commit_if_dirty(agent_dir(current["id"]), f"skill: update {name}")
    # message triggers the promote path — commit itself already happened above
    await run_build(current["id"], f"skill: update {name}")
    _workflow_cache.pop(current["id"], None)
    return _parse(path)


@router.delete("/agent/workflows/{name}", status_code=204)
async def delete_workflow(
    name: str,
    current: dict = Depends(get_current_agent),
) -> None:
    path = source_workflows_dir(current["id"]) / f"{name}.md"
    if not path.exists():
        raise HTTPException(404, f"Skill {name!r} not found")

    path.unlink()
    (deployed_workflows_dir(current["id"]) / f"{name}.md").unlink(missing_ok=True)
    commit_if_dirty(agent_dir(current["id"]), f"skill: remove {name}")
    _workflow_cache.pop(current["id"], None)
