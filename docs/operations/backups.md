# Volume Backups & Recovery (restic)

> For system administrators and DevOps engineers managing backup schedules and disaster recovery.

The `volumes/` directory represents the stateful host data in Agent Builder, holding customer tool source code, Git history, and workspace SQLite databases (`RESTIC.md:3-5`). All other metadata lives in Supabase.

## Backup Architecture

```mermaid
flowchart LR
    A[volumes/:agent_id/workspace/*.db] -->|SQLite .backup API| B[*.db.snapshot]
    B --> C[restic backup volumes/]
    D[volumes/:agent_id/tool/] --> C
    C -->|Encrypted Snapshot| E[(Restic Repository / S3 / R2)]
```

## Backup Procedure

Backups are automated via `scripts/backup_volumes.sh` (`scripts/backup_volumes.sh:1-40`, `RESTIC.md:9-11`):

1. **Consistent SQLite Snapshots**: Copies every `workspace/*.db` using SQLite's online backup API (`sqlite3 <db> ".backup <db>.snapshot"`), preventing database corruption during concurrent writes (`RESTIC.md:38-41`).
2. **Encrypted Backup**: Performs `restic backup` on the `volumes/` directory.
3. **Retention Pruning**: Applies retention policies keeping 7 daily snapshots and 4 weekly snapshots (`RESTIC.md:10`, `scripts/backup_volumes.sh:29`):
   ```bash
   restic forget --keep-daily 7 --keep-weekly 4 --prune
   ```

## Running a Manual Backup

```bash
./scripts/backup_volumes.sh
```

## Restore Procedure

To restore data from the latest snapshot (`RESTIC.md:46-59`):

```bash
export RESTIC_REPOSITORY=/Users/Shared/restic/agent_builder
export RESTIC_PASSWORD_FILE=/Users/Shared/restic/agent_builder.pass

# List available snapshots
restic snapshots

# Restore latest snapshot to temporary directory
restic restore latest --target /tmp/restore

# Verify database integrity on restored snapshot
sqlite3 /tmp/restore/volumes/<agent_id>/workspace/store.db.snapshot "PRAGMA integrity_check;"
```

## Production S3 / Cloudflare R2 Configuration

In production, point restic to an off-machine S3-compatible bucket (`RESTIC.md:66-74`):

```bash
export RESTIC_REPOSITORY="s3:https://<account_id>.r2.cloudflarestorage.com/agent-backups"
export AWS_ACCESS_KEY_ID="<key_id>"
export AWS_SECRET_ACCESS_KEY="<secret_key>"
```

Schedule the backup nightly via host cron (`RESTIC.md:79-81`):

```text
30 3 * * * /path/to/scripts/backup_volumes.sh >> /var/log/restic-backup.log 2>&1
```
