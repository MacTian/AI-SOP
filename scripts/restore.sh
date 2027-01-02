#!/usr/bin/env bash
# Restore an AI-SOP backup created by scripts/backup.sh.
# Usage: scripts/restore.sh <backup_dir> [--yes]
# Refuses to run without --yes unless run interactively and confirmed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ $# -lt 1 ]; then
  echo "Usage: scripts/restore.sh <backup_dir> [--yes]" >&2
  exit 2
fi

BACKUP_DIR="$(cd "$1" && pwd)"
ASSUME_YES="${2:-}"

if [ ! -f "$BACKUP_DIR/manifest.txt" ]; then
  echo "ERROR: $BACKUP_DIR does not look like an AI-SOP backup" >&2
  exit 1
fi

if [ -f "$BACKUP_DIR/SHA256SUMS" ]; then
  echo "==> Verifying backup checksums"
  (cd "$BACKUP_DIR" && sha256sum -c SHA256SUMS)
fi

if [ "$ASSUME_YES" != "--yes" ]; then
  echo "This will overwrite the current database and runtime files from:"
  echo "  $BACKUP_DIR"
  read -r -p "Type RESTORE to continue: " reply
  if [ "$reply" != "RESTORE" ]; then
    echo "Aborted."
    exit 1
  fi
fi

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi
DATABASE_URL="${SOP_DATABASE_URL:-sqlite:///./data/sop_monitor.db}"

echo "==> Taking a safety backup before restore"
bash "$ROOT/scripts/backup.sh" "$ROOT/backups/pre-restore" >/dev/null || \
  echo "WARNING: pre-restore safety backup failed; continuing" >&2

case "$DATABASE_URL" in
  sqlite:///*)
    DB_PATH="${DATABASE_URL#sqlite:///}"
    if [ ! -f "$BACKUP_DIR/sop_monitor.db" ]; then
      echo "ERROR: backup has no sop_monitor.db" >&2
      exit 1
    fi
    mkdir -p "$(dirname "$DB_PATH")"
    rm -f "$DB_PATH-wal" "$DB_PATH-shm"
    cp "$BACKUP_DIR/sop_monitor.db" "$DB_PATH"
    ;;
  postgresql+psycopg://*|postgresql://*)
    if ! command -v pg_restore >/dev/null 2>&1; then
      echo "ERROR: pg_restore is required for PostgreSQL restores" >&2
      exit 1
    fi
    PG_URL="${DATABASE_URL/postgresql+psycopg:\/\//postgresql:\/\/}"
    pg_restore --clean --if-exists --no-owner --dbname "$PG_URL" \
      "$BACKUP_DIR/postgres.dump"
    ;;
  *)
    echo "ERROR: unsupported SOP_DATABASE_URL: $DATABASE_URL" >&2
    exit 1
    ;;
esac

if [ -f "$BACKUP_DIR/runtime-files.tar.gz" ]; then
  echo "==> Restoring runtime files"
  tar -xzf "$BACKUP_DIR/runtime-files.tar.gz" -C "$ROOT"
fi

echo "==> Restore complete. Restart the service and verify:"
echo "    curl -fsS http://127.0.0.1:8000/health"
echo "    curl -fsS -H \"Authorization: Bearer <token>\" http://127.0.0.1:8000/api/audit/verify"
