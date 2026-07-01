"""WASI sandbox configuration helpers."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class WasiSandboxConfig:
    """Describes what a Wasm module is allowed to access."""
    workspace_path: str
    timeout_seconds: int = 30
    # hostnames the tool may reach via host_http; None = allow all
    allowed_hosts: list[str] | None = None
    # env vars explicitly passed into the module (never inherits host env)
    env_vars: dict[str, str] = field(default_factory=dict)

    def apply_to_wasi_config(self, wasi_config) -> None:
        """Apply sandbox settings to a wasmtime WasiConfig instance."""
        workspace = str(Path(self.workspace_path).resolve())
        Path(workspace).mkdir(parents=True, exist_ok=True)

        # Map host workspace_path → /workspace inside the module
        wasi_config.preopen_dir(workspace, "/workspace")

        # Only pass explicitly whitelisted env vars — never inherit host env.
        # `env` is a settable property taking a list of (key, value) pairs.
        if self.env_vars:
            wasi_config.env = list(self.env_vars.items())
