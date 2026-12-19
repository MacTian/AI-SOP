#!/usr/bin/env python3
"""Copy AI SOP Monitor data from SQLite to PostgreSQL."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.migration import migrate_database  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Copy AI SOP Monitor tables from SQLite to PostgreSQL."
    )
    parser.add_argument(
        "--source", required=True, help="SQLAlchemy URL, e.g. sqlite:///./sop_monitor.db"
    )
    parser.add_argument(
        "--target",
        required=True,
        help="Target URL, e.g. postgresql+psycopg://user:pass@host/sop",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Deprecated no-op; non-empty targets are always refused and "
            "must be backed up and cleared explicitly"
        ),
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Count rows without writing"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    counts = migrate_database(
        args.source,
        args.target,
        force=args.force,
        dry_run=args.dry_run,
    )
    print(json.dumps({
        "dry_run": args.dry_run,
        "counts": counts,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
