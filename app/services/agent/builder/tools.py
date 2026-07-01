"""Builder agent tools — build (compile + deploy) and test_tool (wasm call).

Filesystem tools (read, write, edit, grep, glob, ls) are provided by
pydantic-ai-backend's LocalBackend, scoped to the customer's crate directory.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pydantic_ai import RunContext
from pydantic_ai_backends import LocalBackend

from app.config import settings
from app.services.wasm.host import WasmHost
from app.utils.agent.build import _cargo_env, agent_dir as _agent_dir_path, run_build as _run_build
from app.utils.logger import get_logger

logger = get_logger(__name__)

TOOL_FILES = ["src/main.rs", "tools.json", "Cargo.toml"]


@dataclass
class BuilderDeps:
    agent_id: str
    auth_user_id: str
    backend: LocalBackend


def _run(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, env=_cargo_env())


def _git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return _run("git", "-C", repo, *args)


async def _async(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(None, fn, *args)


def _tool_src(agent_id: str) -> str:
    return str(_agent_dir_path(agent_id))


async def list_history(ctx: RunContext[BuilderDeps]) -> str:
    """List the recent versions of the customer's tools (most recent first).
    Use before rolling back to know how many steps to go back.
    """
    src = _tool_src(ctx.deps.agent_id)
    out = await _async(lambda: _git(src, "log", "--format=%h  %s", "-n", "15").stdout)
    return out or "no history yet"


async def build(ctx: RunContext[BuilderDeps], commit_message: str = "") -> str:
    """Compile the customer's Rust crate and deploy tools.wasm.
    Returns full stdout+stderr — check for 'error[' to detect compile failures.
    Only pass commit_message once all tests are green.
    """
    output = await _run_build(ctx.deps.agent_id, commit_message)
    logger.debug("builder_build", agent_id=ctx.deps.agent_id)
    return output


async def test_tool(ctx: RunContext[BuilderDeps], tool_name: str, params: dict) -> str:
    """Call a wasm tool and return the result as JSON.
    Runs the staged build when one exists (build without commit_message), otherwise
    the live wasm. Use for both happy-path and error cases (missing params must
    return success:false).
    """
    from app.services.database import AgentService
    from app.services.wasm.config import WasiSandboxConfig

    volume = Path(settings.volumes_base_path) / ctx.deps.agent_id
    wasm = volume / "tools.staging.wasm"
    if not wasm.exists():
        wasm = volume / "tools.wasm"
    if not wasm.exists():
        return f"no built wasm found in {volume} — run build first"

    ws = str((volume / "workspace").resolve())
    Path(ws).mkdir(parents=True, exist_ok=True)

    secrets = await AgentService.get_secrets(ctx.deps.agent_id)
    sandbox = WasiSandboxConfig(workspace_path=ws, env_vars=secrets)
    host = WasmHost(str(wasm), ws, agent_id=ctx.deps.agent_id, sandbox=sandbox)
    return json.dumps(await host.call_tool(tool_name, params))


async def rollback(
    ctx: RunContext[BuilderDeps],
    steps: int = 1,
    commit_id: str | None = None,
    confirmed: bool = False,
) -> str:
    """Roll the customer's tools back to an earlier version and redeploy it.

    Provide either commit_id (a hash from list_history) OR steps:
      steps=0  — discard uncommitted edits, restore last shipped version.
      steps=1  — undo the most recent shipped change (default).
      steps=N  — go N versions back.

    Always call first with confirmed=False (the default) to show the user what will
    be restored and ask for confirmation. Only call with confirmed=True after the user
    explicitly agrees to proceed.
    The rollback is recorded as a new version. Rebuilds and redeploys automatically.
    """
    agent_id = ctx.deps.agent_id
    src = _tool_src(agent_id)

    if commit_id:
        ref, deploy_msg = [commit_id], f"rollback: restore {commit_id}"
    elif steps == 0:
        # Nothing to discard → no checkout, no rebuild, no redeploy
        status = (await _async(lambda: _git(src, "status", "--porcelain", "--", *TOOL_FILES, "webhooks.yaml", "workflows/").stdout)).strip()
        if not status:
            return "nothing to discard — the working files already match the last shipped version"
        ref, deploy_msg = [], "rollback: discard current changes"
    else:
        count = int((await _async(lambda: _git(src, "rev-list", "--count", "HEAD").stdout)).strip() or "0")
        if steps >= count:
            return f"can't go back {steps} version(s) — only {count} version(s) exist"
        ref, deploy_msg = [f"HEAD~{steps}"], f"rollback: {steps} version(s) back"

    if not confirmed:
        target_ref = ref[0] if ref else "HEAD"
        info = await _async(lambda: _git(src, "log", "--format=%h  %s", "-n", "1", target_ref).stdout)
        target = info.strip() or target_ref
        label = (
            f"commit {commit_id}" if commit_id
            else "last shipped version (discard uncommitted changes)" if steps == 0
            else f"{steps} version(s) back"
        )
        return f"CONFIRM_REQUIRED: restore to {label} — {target}"

    await _async(lambda: (
        _git(src, "checkout", *ref, "--", *TOOL_FILES),
        _git(src, "checkout", *ref, "--", "webhooks.yaml"),
        _git(src, "checkout", *ref, "--", "workflows/"),
    ))

    output = await _run_build(agent_id, deploy_msg)
    logger.info("builder_rollback", agent_id=agent_id, steps=steps, commit_id=commit_id)
    return output or "rolled back and redeployed"


async def get_recent_events(ctx: RunContext[BuilderDeps], limit: int = 50) -> str:
    """Return the most recent agent events as JSON.
    Use this to diagnose why a webhook, tool, or agent run failed.
    """
    from app.services.database import EventService
    events = await EventService.recent(ctx.deps.agent_id, limit)
    return "\n".join(json.dumps(e) for e in events) if events else "no events recorded yet"


async def get_prompt(ctx: RunContext[BuilderDeps]) -> str:
    """Return the agent's current system prompt — the live persona and
    instructions the deployed agent runs with."""
    from app.services.database import AgentService

    row = await AgentService.get_by_id(ctx.deps.agent_id)
    if not row:
        return "agent not found"
    return row.get("system_prompt") or "(empty system prompt)"


async def update_prompt(ctx: RunContext[BuilderDeps], system_prompt: str) -> str:
    """Replace the agent's system prompt. Takes effect on the next message.
    Read the current prompt with get_prompt first when making a partial change.
    """
    from app.context import AgentContext
    from app.services.database import AgentService

    if not system_prompt.strip():
        return "system_prompt must not be empty"

    updated = await AgentService.update(ctx.deps.agent_id, {"system_prompt": system_prompt})
    if not updated:
        return "agent not found"
    AgentContext.invalidate_cache(ctx.deps.agent_id)
    logger.info("builder_update_prompt", agent_id=ctx.deps.agent_id)
    return f"prompt updated ({len(system_prompt)} chars) — live on the next message"


async def checkout(ctx: RunContext[BuilderDeps], commit_id: str) -> str:
    """Restore the customer's source files to a specific commit without rebuilding.

    Useful for inspecting or editing an older version before deciding whether to
    build and deploy it. Use list_history() to get valid commit hashes.
    """
    agent_id = ctx.deps.agent_id
    src = _tool_src(agent_id)

    check = await _async(lambda: _git(src, "cat-file", "-t", commit_id))
    if check.returncode != 0 or check.stdout.strip() != "commit":
        return f"unknown commit: {commit_id!r}"

    result = await _async(lambda: (
        _git(src, "checkout", commit_id, "--", *TOOL_FILES),
        _git(src, "checkout", commit_id, "--", "webhooks.yaml"),
        _git(src, "checkout", commit_id, "--", "workflows/"),
    )[-1])
    if result.returncode != 0:
        return result.stderr or "checkout failed"

    logger.info("builder_checkout", agent_id=agent_id, commit_id=commit_id)
    return f"checked out {commit_id} — files restored, not yet deployed. Call build() to compile and deploy."
