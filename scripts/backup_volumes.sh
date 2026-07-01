#!/usr/bin/env bash
# Nightly restic backup of volumes/ — every customer's tool source, git
# history, and workspace data. Supabase covers the rest of the platform state.
#
# Repo + password default to /Users/Shared/restic (internal disk, survives
# a LINDISK failure). Point RESTIC_REPOSITORY at an S3/R2 bucket to go
# off-machine; nothing else changes.
#
# Restore:
#   restic -r <repo> --password-file <pass> snapshots
#   restic -r <repo> --password-file <pass> restore latest --target /tmp/restore
# Prefer the *.db.snapshot files over the live *.db copies — they are taken
# with SQLite's online backup API and are always consistent.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VOLUMES="$REPO_ROOT/volumes"
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-/Users/Shared/restic/agent_builder}"
export RESTIC_PASSWORD_FILE="${RESTIC_PASSWORD_FILE:-/Users/Shared/restic/agent_builder.pass}"
RESTIC="${RESTIC:-/opt/homebrew/bin/restic}"

# Live .db files may be mid-write while we copy them.
find "$VOLUMES" -path '*/workspace/*.db' -print0 | while IFS= read -r -d '' db; do
  /usr/bin/sqlite3 "$db" ".backup '$db.snapshot'"
done

"$RESTIC" backup "$VOLUMES" --exclude '*.staging.wasm' --tag nightly
"$RESTIC" forget --keep-daily 7 --keep-weekly 4 --prune
