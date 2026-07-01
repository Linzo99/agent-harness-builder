"""Shared build utilities — compile/deploy Wasm tools and commit source changes."""
from __future__ import annotations

import os
import asyncio
import subprocess
from pathlib import Path

from app.config import settings


def agent_dir(agent_id: str) -> Path:
    return Path(settings.volumes_base_path) / agent_id / "data"


def source_workflows_dir(agent_id: str) -> Path:
    return agent_dir(agent_id) / "workflows"


def deployed_workflows_dir(agent_id: str) -> Path:
    return Path(settings.volumes_base_path) / agent_id / "workflows"


def _cargo_env() -> dict:
    env = os.environ.copy()
    cargo_home = os.environ.get("CARGO_HOME", str(Path.home() / ".cargo"))
    env["PATH"] = f"{cargo_home}/bin:{env.get('PATH', '')}"
    return env


async def ensure_crate(agent_id: str) -> Path:
    """Scaffold the agent's crate on first use; returns the crate directory."""
    crate = agent_dir(agent_id)
    if not crate.exists():
        script = settings.scripts_path + "/build_customer_tool.sh"
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: subprocess.run([script, agent_id], capture_output=True, env=_cargo_env()),
        )
    return crate


async def run_build(agent_id: str, commit_message: str = "") -> str:
    """Compile and deploy the agent's Wasm tools (including workflow sync).

    Calls build_customer_tool.sh which compiles Rust → wasm, copies tools.json,
    webhooks.yaml, and syncs tool/workflows/ to the deployed workflows/ directory.
    Returns full stdout+stderr — check for 'error[' to detect compile failures.
    Only pass commit_message once tests are green (same semantics as the script).
    """
    script = settings.scripts_path + "/build_customer_tool.sh"
    cmd = [script, agent_id]
    if commit_message:
        cmd.append(commit_message)
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None,
        lambda: subprocess.run(cmd, capture_output=True, text=True, env=_cargo_env()),
    )
    return result.stdout + result.stderr


def commit_if_dirty(agent_dir: Path, message: str) -> None:
    """Stage and commit any unsaved changes to tracked tool files.

    Covers additions, modifications, and deletions across:
    src/main.rs, tools.json, Cargo.toml, webhooks.yaml, and workflows/.
    No-ops if the working tree is clean.
    """
    repo = str(agent_dir)

    watched = ["src/main.rs", "tools.json", "Cargo.toml", "webhooks.yaml", "workflows/"]
    status = subprocess.run(
        ["git", "-C", repo, "status", "--porcelain", "--"] + watched,
        capture_output=True,
        text=True,
    ).stdout.strip()

    if not status:
        return

    msg = (message.strip().replace("\n", " ") or "update tools")[:80]

    static_files = ["src/main.rs", "tools.json", "Cargo.toml"]
    if (agent_dir / "webhooks.yaml").exists():
        static_files.append("webhooks.yaml")

    subprocess.run(["git", "-C", repo, "add", "--"] + static_files, capture_output=True)

    if (agent_dir / "workflows").is_dir():
        subprocess.run(["git", "-C", repo, "add", "-A", "--", "workflows/"], capture_output=True)

    subprocess.run(["git", "-C", repo, "commit", "-m", msg], capture_output=True)
