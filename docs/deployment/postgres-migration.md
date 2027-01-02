# SQLite → PostgreSQL Migration

Use this for pilots that outgrow the single-file SQLite database. The copy
preserves primary keys and resets PostgreSQL sequences afterwards.

## 1. Back up and stop writes

Stop the monitor (or put it behind a maintenance window). Take a SQLite
backup:

```bash
sqlite3 sop_monitor.db ".backup 'sop_monitor-backup.db'"
```

Keep the original database file; it is the rollback path.

## 2. Prepare PostgreSQL

```bash
createdb sop
export SOP_DATABASE_URL='postgresql+psycopg://sop:secret@db:5432/sop'
alembic upgrade head
```

Application startup verifies that PostgreSQL is at the single current Alembic
head. Starting against an empty or stale schema fails instead of creating
unversioned tables.

## 3. Dry run, then copy

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --source sqlite:///./sop_monitor.db \
  --target "$SOP_DATABASE_URL" \
  --dry-run

python scripts/migrate_sqlite_to_postgres.py \
  --source sqlite:///./sop_monitor.db \
  --target "$SOP_DATABASE_URL"
```

The script refuses to write into non-empty tables, including when `--force`
is passed (`--force` is a deprecated no-op). If a previous attempt left
partial data, back up the target and have the operator explicitly clear the
affected tables before retrying. Never bypass the non-empty guard.

## 4. Verify

- Compare row counts from the script with `SELECT count(*)` per table.
- Start the app against PostgreSQL and check `/health`.
- Open `/api/audit/` as admin and call `/api/audit/verify`; the hash chain
  must report `"valid": true`.
- Run one SOP cycle and confirm records/screenshots are written.

## 5. Rollback

Point `SOP_DATABASE_URL` back at the SQLite backup and restart. Keep the
PostgreSQL database for investigation; do not delete the backup until the
new deployment has been stable for an agreed period.


## Docker Compose 快速启用 PostgreSQL

仓库提供独立 override：

```bash
# .env 中设置 POSTGRES_PASSWORD
docker compose -f docker-compose.yml -f docker-compose.postgres.yml \
  run --rm sop-monitor python3 -m alembic upgrade head
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build -d
```

`SOP_DATABASE_URL` 会指向 Compose 内置的 `postgres:16` 服务，数据保存于
`sop-postgres` 命名卷。升级前请按 [备份恢复手册](backup-restore.md) 归档。
