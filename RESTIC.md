# Backups — restic

`volumes/` is the only irreplaceable state on the host: every customer's tool
source + git history and their workspace data (SQLite order/refund databases).
Everything else lives in Supabase, which has its own managed backups. The
`.wasm` binaries recompile from source, and `build_cache/` is disposable —
neither needs backing up.

`scripts/backup_volumes.sh` does one full run: consistent SQLite copies,
`restic backup` of `volumes/`, then retention (keep 7 daily / 4 weekly).

## One-time setup

```bash
brew install restic          # macOS — Linux: apt/dnf install restic

mkdir -p /Users/Shared/restic && chmod 700 /Users/Shared/restic
openssl rand -base64 24 > /Users/Shared/restic/agent_builder.pass
chmod 600 /Users/Shared/restic/agent_builder.pass

restic -r /Users/Shared/restic/agent_builder \
       --password-file /Users/Shared/restic/agent_builder.pass init
```

⚠️ **Save the password somewhere safe (password manager).** The repository is
encrypted with it — losing the password means losing the backups.

The defaults above keep the repository on the Mac's internal disk, so an
external-disk failure can't take the data and its backup together. Override
with env vars to point elsewhere (see Production below).

## Running a backup

```bash
scripts/backup_volumes.sh
```

Before uploading, the script copies every `workspace/*.db` with SQLite's
online backup API (`sqlite3 <db> ".backup <db>.snapshot"`) — a live database
written mid-copy would risk a corrupt backup; the `.snapshot` is always
consistent.

## Restoring

```bash
export RESTIC_REPOSITORY=/Users/Shared/restic/agent_builder
export RESTIC_PASSWORD_FILE=/Users/Shared/restic/agent_builder.pass

restic snapshots                                   # list, pick an ID
restic restore latest --target /tmp/restore        # or an ID instead of latest
restic ls latest                                   # browse without restoring
```

When restoring a SQLite database, prefer the `*.db.snapshot` file over the
live `*.db` copy, and verify it:

```bash
sqlite3 orders.db.snapshot "PRAGMA integrity_check;"
```

Do a restore drill after any setup change — an untested backup is a hope,
not a backup.

## Production

1. **Off-machine repository** — point at any S3-compatible bucket
   (Cloudflare R2 has free egress); nothing else changes:

   ```bash
   export RESTIC_REPOSITORY="s3:https://<account>.r2.cloudflarestorage.com/agent-backups"
   export AWS_ACCESS_KEY_ID=...
   export AWS_SECRET_ACCESS_KEY=...
   restic init                  # once, then run the script as usual
   ```

2. **Schedule it nightly** — host cron or a systemd timer, *not* the app's
   scheduler: the backup must fire even when the app is down.

   ```
   30 3 * * * /path/to/builder_backend/scripts/backup_volumes.sh >> /var/log/restic-backup.log 2>&1
   ```

   A systemd timer is nicer (journalctl logs, `OnFailure=` alerting); cron
   fails silently.

3. **Check on it occasionally** — `restic snapshots` should show recent
   entries; `restic check` validates repository integrity.
