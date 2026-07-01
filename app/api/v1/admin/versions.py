from __future__ import annotations

import subprocess

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.deps import get_current_agent
from app.utils.agent.build import agent_dir, run_build
from app.utils.agent.skills import _workflow_cache

router = APIRouter()

_TOOL_FILES = ["src/main.rs", "tools.json", "Cargo.toml"]


def _git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


@router.get("/agent/versions")
async def list_versions(current: dict = Depends(get_current_agent)) -> list[dict]:
    src = str(agent_dir(current["id"]))
    result = _git(src, "log", "--format=%H|%h|%s|%ci", "-n", "20")
    if result.returncode != 0 or not result.stdout.strip():
        return []
    versions = []
    for line in result.stdout.strip().splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            versions.append({
                "commit": parts[0],
                "short":   parts[1],
                "message": parts[2],
                "date":    parts[3].strip(),
            })
    return versions


@router.post("/agent/versions/{commit_id}/rollback")
async def rollback_version(
    commit_id: str,
    current: dict = Depends(get_current_agent),
) -> dict:
    src = str(agent_dir(current["id"]))

    check = _git(src, "cat-file", "-t", commit_id)
    if check.returncode != 0 or check.stdout.strip() != "commit":
        raise HTTPException(404, f"Unknown commit: {commit_id!r}")

    # Restore tracked tool files from target commit (errors ignored — file may not exist in that commit)
    _git(src, "checkout", commit_id, "--", *_TOOL_FILES)
    _git(src, "checkout", commit_id, "--", "webhooks.yaml")
    _git(src, "checkout", commit_id, "--", "workflows/")

    deploy_msg = f"rollback: restore {commit_id[:7]}"
    output = await run_build(current["id"], deploy_msg)
    _workflow_cache.pop(current["id"], None)

    return {"commit": commit_id, "output": output}
