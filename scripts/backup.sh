#!/usr/bin/env bash
# Backup AI-SOP database and runtime files into a timestamped directory.
# Usage: scripts/backup.sh [backup_root]   (default: ./backups)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

BACKUP_ROOT="${1:-$ROOT/backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$BACKUP_ROOT/$STAMP"
mkdir -p "$OUT"

DATABASE_URL="${SOP_DATABASE_URL:-sqlite:///./data/sop_monitor.db}"

echo "==> Backing up database: $DATABASE_URL"
case "$DATABASE_URL" in
  sqlite:///*)
    DB_PATH="${DATABASE_URL#sqlite:///}"
    if [ ! -f "$DB_PATH" ]; then
      echo "ERROR: SQLite database not found: $DB_PATH" >&2
      exit 1
    fi
    python3 - "$DB_PATH" "$OUT/sop_monitor.db" <<'PY'
import sqlite3
import sys

source_path, dest_path = sys.argv[1], sys.argv[2]
src = sqlite3.connect(source_path)
dst = sqlite3.connect(dest_path)
try:
    src.backup(dst)
finally:
    dst.close()
    src.close()
PY
    ;;
  postgresql+psycopg://*|postgresql://*)
    if ! command -v pg_dump >/dev/null 2>&1; then
      echo "ERROR: pg_dump is required for PostgreSQL backups" >&2
      exit 1
    fi
    PG_URL="${DATABASE_URL/postgresql+psycopg:\/\//postgresql:\/\/}"
    pg_dump --format=custom --file "$OUT/postgres.dump" "$PG_URL"
    ;;
  *)
    echo "ERROR: unsupported SOP_DATABASE_URL: $DATABASE_URL" >&2
    exit 1
    ;;
esac

echo "==> Archiving runtime files"
FILES=()
for path in \
  sop_definitions \
  screenshots \
  runtime \
  trained_models \
  sop_bindings.yaml \
  dead_letters.jsonl \
  models/trusted_models.json; do
  if [ -e "$path" ]; then
    FILES+=("$path")
  fi
done
if [ "${#FILES[@]}" -gt 0 ]; then
  tar -czf "$OUT/runtime-files.tar.gz" "${FILES[@]}"
fi

{
  echo "created_at_utc=$STAMP"
  echo "database_url_kind=${DATABASE_URL%%:*}"
  echo "repo_version=$(python3 -c 'from backend.version import __version__; print(__version__)' 2>/dev/null || echo unknown)"
  echo "git_commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"
} > "$OUT/manifest.txt"

(
  cd "$OUT"
  sha256sum ./* 2>/dev/null > SHA256SUMS || true
)

echo "==> Backup complete: $OUT"
ls -lh "$OUT"
