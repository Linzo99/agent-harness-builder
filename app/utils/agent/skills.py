"""Load Anthropic-style Markdown skills as on-demand agent capabilities.

A skill file is Markdown with `name`/`description` YAML frontmatter:

    ---
    name: setup-webhook
    description: When and how to connect an external service…
    ---
    <the instructions body>

`load_skill` turns it into a deferred `Capability`: the agent sees only the
id + description in its catalog, and the body is sent just-in-time when the
model loads the capability — keeping the base prompt lean.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from cachetools import LRUCache
from pydantic_ai.capabilities import Capability

from app.config import settings

# agent_id → (dir_mtime, capabilities); bounded so inactive agents are evicted under memory pressure
_workflow_cache: LRUCache[str, tuple[float, list[Capability]]] = LRUCache(
    maxsize=settings.workflow_cache_max_size
)


def load_skill(path: Path) -> Capability:
    """Build a deferred `Capability` from a `name`/`description` frontmatter Markdown file."""
    _, frontmatter, body = path.read_text().split("---", 2)
    meta = yaml.safe_load(frontmatter)
    return Capability(
        id=meta["name"],
        description=meta["description"],
        instructions=body.strip(),
        defer_loading=True,
    )


def load_workflows(agent_id: str, volumes_base: str) -> list[Capability]:
    """Return a deferred Capability for each workflow .md in volumes/{id}/workflows/.

    Results are cached by directory mtime — reloads automatically after a rebuild.
    """
    workflows_dir = Path(volumes_base) / agent_id / "workflows"
    if not workflows_dir.is_dir():
        _workflow_cache.pop(agent_id, None)
        return []

    dir_mtime = workflows_dir.stat().st_mtime
    cached = _workflow_cache.get(agent_id)
    if cached and cached[0] == dir_mtime:
        return cached[1]

    result = [load_skill(path) for path in sorted(workflows_dir.glob("*.md"))]
    _workflow_cache[agent_id] = (dir_mtime, result)
    return result
