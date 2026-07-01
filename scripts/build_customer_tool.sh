#!/usr/bin/env bash
# Scaffold, compile, deploy, and version-control a customer's Wasm tools.
#
#   scripts/build_customer_tool.sh <customer_id> [commit message]
#
# Per-customer Rust source lives in volumes/<customer_id>/data/ (scaffolded inline
# on first run), a SIBLING of volumes/<id>/workspace. The builder agent is scoped to
# data/ only — it cannot reach the live workspace data. This script compiles the
# crate to wasm32-wasip1 and deploys it:
#   without a commit message — stages to volumes/<id>/tools.staging.wasm only
#     (the live assistant is untouched; test_tool runs the staged wasm)
#   with a commit message — promotes everything live (tools.wasm, tools.json,
#     webhooks.yaml, workflows/) and commits the source
#
# Rollback:
#   git -C volumes/<id>/data log --oneline
#   git -C volumes/<id>/data checkout <sha> -- src/main.rs tools.json
#   scripts/build_customer_tool.sh <id> "rollback to <sha>"
set -euo pipefail

CUSTOMER_ID="${1:?usage: build_customer_tool.sh <customer_id> [commit message]}"
COMMIT_MSG="${2:-}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VOLUME="$ROOT/volumes/$CUSTOMER_ID"
SRC="$VOLUME/data"                       # crate root — sibling of workspace/
SHARED_TARGET="$ROOT/build_cache"        # cross-customer cargo target

CRATE="tool_${CUSTOMER_ID//[^a-zA-Z0-9_]/_}"

# Prefer the venv Python (guaranteed 3.12) over whatever system python3 resolves to
PYTHON="${PYTHON:-$ROOT/.venv/bin/python3}"
[ -x "$PYTHON" ] || PYTHON="python3"

# wasi-sdk lets C-FFI crates (e.g. rusqlite/bundled SQLite) compile to wasm.
# If present, point cc-rs at it for the wasm target only (host build scripts/
# proc-macros keep using the system compiler).
for _p in "${WASI_SDK_PATH:-}" /opt/wasi-sdk "$HOME/.local/share/wasi-sdk"; do
  if [ -n "$_p" ] && [ -x "$_p/bin/clang" ]; then
    export CC_wasm32_wasip1="$_p/bin/clang"
    export AR_wasm32_wasip1="$_p/bin/llvm-ar"
    export CFLAGS_wasm32_wasip1="--sysroot=$_p/share/wasi-sysroot"
    break
  fi
done

# ── Scaffold on first run ─────────────────────────────────────────────────────
if [ ! -d "$SRC" ]; then
  echo "scaffolding $SRC"
  mkdir -p "$SRC/src"

  # Minimal Cargo.toml
  cat > "$SRC/Cargo.toml" << TOML
[package]
name = "$CRATE"
version = "0.1.0"
edition = "2021"

[dependencies]
serde_json = "1"
tools_sdk = { path = "../../../tools_sdk" }

[profile.release]
opt-level = "s"
strip = true
lto = true
TOML

  # Minimal main.rs — blank slate, builder agent adds tools from here
  cat > "$SRC/src/main.rs" << 'RUST'
use serde_json::Value;
use tools_sdk::{err, ok, run, Response};

fn main() {
    run(|tool, _params| match tool {
        unknown => err(format!("unknown tool: {unknown}")),
    });
}
RUST

  # Empty tools.json
  printf '{"tools": []}\n' > "$SRC/tools.json"

  printf 'target/\n' > "$SRC/.gitignore"
  git -C "$SRC" init -q
  git -C "$SRC" config user.name  "Agent Builder"
  git -C "$SRC" config user.email "builder@agent-platform.local"
  git -C "$SRC" add src/main.rs tools.json Cargo.toml .gitignore
  git -C "$SRC" commit -q -m "scaffold: empty crate for $CUSTOMER_ID"
  echo "git repo initialised at $SRC"
fi

# ── Validate tools.json ───────────────────────────────────────────────────────
"${PYTHON}" - "$SRC/tools.json" << 'EOF'
import json, sys
path = sys.argv[1]
try:
    data = json.loads(open(path).read())
except json.JSONDecodeError as e:
    print(f"error: tools.json is not valid JSON: {e}", file=sys.stderr)
    sys.exit(1)
if "tools" not in data or not isinstance(data["tools"], list):
    print("error: tools.json must have a top-level 'tools' array", file=sys.stderr)
    sys.exit(1)
for t in data["tools"]:
    if not t.get("name") or not t.get("description"):
        print(f"error: every tool must have 'name' and 'description' (got: {t})", file=sys.stderr)
        sys.exit(1)
print(f"tools.json valid — {len(data['tools'])} tool(s)")
EOF

# ── Validate webhooks.yaml (optional file) ────────────────────────────────────
if [ -f "$SRC/webhooks.yaml" ]; then
  "${PYTHON}" - "$SRC/webhooks.yaml" << 'EOF'
import sys, yaml
path = sys.argv[1]
try:
    data = yaml.safe_load(open(path).read()) or {}
except yaml.YAMLError as e:
    print(f"error: webhooks.yaml is not valid YAML: {e}", file=sys.stderr)
    sys.exit(1)
integrations = data.get("integrations")
if not isinstance(integrations, dict) or not integrations:
    print("error: webhooks.yaml must have a non-empty 'integrations' mapping", file=sys.stderr)
    sys.exit(1)
for name, cfg in integrations.items():
    if not isinstance(cfg.get("events"), dict) or not cfg["events"]:
        print(f"error: integration '{name}' must declare at least one event under 'events'", file=sys.stderr)
        sys.exit(1)
print(f"webhooks.yaml valid — {len(integrations)} integration(s)")
EOF
fi

# ── Normalize Cargo.toml ──────────────────────────────────────────────────────
# The crate name and the tools_sdk path dependency are platform-managed: the
# build pipeline depends on them. The builder agent only legitimately ADDS
# dependencies (e.g. rusqlite). Regenerate the manifest deterministically,
# keeping any extra deps but forcing the correct name + tools_sdk path. This
# self-heals a manifest the agent rewrote with a wrong name or a bogus dep source.
"${PYTHON}" - "$SRC/Cargo.toml" "$CRATE" << 'EOF'
import sys, tomllib
cargo, crate = sys.argv[1], sys.argv[2]
try:
    with open(cargo, "rb") as f:
        data = tomllib.load(f)
except Exception as e:
    print(f"warning: Cargo.toml unparseable ({e}); leaving as-is", file=sys.stderr)
    sys.exit(0)

deps  = data.get("dependencies", {}) or {}
extra = {k: v for k, v in deps.items() if k not in ("serde_json", "tools_sdk")}

def fmt(v):
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, str):  return f'"{v}"'
    if isinstance(v, list): return "[" + ", ".join(fmt(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {fmt(x)}" for k, x in v.items()) + " }"
    return f'"{v}"'

lines = [
    "[package]", f'name = "{crate}"', 'version = "0.1.0"', 'edition = "2021"', "",
    "[dependencies]", 'serde_json = "1"', 'tools_sdk = { path = "../../../tools_sdk" }',
]
for k, v in extra.items():
    lines.append(f"{k} = {fmt(v)}")
lines += ["", "[profile.release]", 'opt-level = "s"', "strip = true", "lto = true"]
open(cargo, "w").write("\n".join(lines) + "\n")
EOF

# ── Guard: the crate must be a binary (src/main.rs with fn main) ──────────────
# A lib-only crate (src/lib.rs, no main.rs) produces NO binary, and we would
# otherwise deploy a stale .wasm from a previous build. Fail loudly instead.
if [ ! -f "$SRC/src/main.rs" ]; then
  echo "error: $SRC/src/main.rs is missing. Tools live in src/main.rs (a binary crate with fn main). Do not use src/lib.rs." >&2
  exit 1
fi

ARTIFACT="$SHARED_TARGET/wasm32-wasip1/release/$CRATE.wasm"

# ── Compile ───────────────────────────────────────────────────────────────────
# Remove any prior artifact so a build that produces no binary can't masquerade
# as success by leaving a stale .wasm behind.
rm -f "$ARTIFACT"
( cd "$SRC" && CARGO_TARGET_DIR="$SHARED_TARGET" \
    cargo build --release --target wasm32-wasip1 )

if [ ! -f "$ARTIFACT" ]; then
  echo "error: build produced no wasm binary ($CRATE.wasm). src/main.rs must define fn main()." >&2
  exit 1
fi

# ── Deploy ────────────────────────────────────────────────────────────────────
# Stage vs promote: a build WITHOUT a commit message goes to tools.staging.wasm
# only — the live assistant (tools.wasm, tools.json, webhooks, workflows) is
# untouched, so untested code is never exposed to customers. test_tool runs the
# staged wasm. A build WITH a commit message promotes everything live.
# First deploy (no tools.wasm yet) always promotes — there is no live version
# to protect, and the scaffold must be runnable.
mkdir -p "$VOLUME/workspace"
mkdir -p "$SRC/workflows"

if [ -n "$COMMIT_MSG" ] || [ ! -f "$VOLUME/tools.wasm" ]; then
  mkdir -p "$VOLUME/workflows"
  cp "$ARTIFACT" "$VOLUME/tools.wasm"
  cp "$SRC/tools.json" "$VOLUME/tools.json"
  # webhooks.yaml is optional — deploy it beside the tools when the customer has one.
  [ -f "$SRC/webhooks.yaml" ] && cp "$SRC/webhooks.yaml" "$VOLUME/webhooks.yaml" && echo "deployed → $VOLUME/webhooks.yaml"
  # workflows/ — sync all .md files from data/workflows/ to volume/workflows/.
  if [ -d "$SRC/workflows" ]; then
    cp -r "$SRC/workflows/." "$VOLUME/workflows/" && echo "deployed → $VOLUME/workflows/"
  fi
  rm -f "$VOLUME/tools.staging.wasm"

  echo "deployed → $VOLUME/tools.wasm  (+ tools.json)"
  echo "the platform will hot-reload it on the next message (mtime changed)"
else
  cp "$ARTIFACT" "$VOLUME/tools.staging.wasm"
  echo "staged → $VOLUME/tools.staging.wasm (test_tool runs this; live assistant untouched)"
  echo "pass a commit message to promote it live"
fi

# ── Commit source — only when an explicit message is passed ───────────────────
# Compare against HEAD (not just the unstaged worktree) so a rollback, which
# `git checkout`s old content into the index, is still detected and committed.
if [ -n "$COMMIT_MSG" ]; then
  # Stage first (webhooks.yaml only if present, else `git add` aborts), then compare
  # the index to HEAD — this also detects a brand-new, previously-untracked webhooks.yaml.
  git -C "$SRC" add src/main.rs tools.json Cargo.toml
  [ -f "$SRC/webhooks.yaml" ] && git -C "$SRC" add webhooks.yaml
  if ! git -C "$SRC" diff --cached --quiet HEAD 2>/dev/null; then
    git -C "$SRC" commit -q -m "$COMMIT_MSG"
    echo "committed → $(git -C "$SRC" rev-parse --short HEAD) — $COMMIT_MSG"
  else
    echo "no source changes — nothing to commit"
  fi
else
  echo "build only — pass a commit message to record this version"
fi
