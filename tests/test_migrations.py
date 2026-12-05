"""Alembic migration baseline."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_alembic_upgrade_head_creates_schema(tmp_path):
    database = tmp_path / "migrated.db"
    env = os.environ.copy()
    env["SOP_DATABASE_URL"] = f"sqlite:///{database}"

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr

    connection = sqlite3.connect(database)
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {
            "users",
            "operation_records",
            "integration_acks",
            "media_tickets",
            "outbox_events",
            "audit_events",
            "alembic_version",
        } <= tables

        user_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(users)")
        }
        assert {
            "id",
            "username",
            "hashed_password",
            "role",
            "is_active",
            "token_version",
            "legacy_default_password_detected",
            "admin_recovery_required",
            "created_at",
        } <= user_columns

        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            )
        }
        assert {
            "audit_events_no_update",
            "audit_events_no_delete",
        } <= triggers
    finally:
        connection.close()


def test_database_startup_requires_current_alembic_revision(tmp_path):
    from sqlalchemy import create_engine

    from backend.models.database import _verify_alembic_revision

    database = tmp_path / "migrated.db"
    env = os.environ.copy()
    env["SOP_DATABASE_URL"] = f"sqlite:///{database}"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr

    _verify_alembic_revision(create_engine(f"sqlite:///{database}"))

    empty = tmp_path / "empty.db"
    with pytest.raises(RuntimeError, match="Alembic"):
        _verify_alembic_revision(create_engine(f"sqlite:///{empty}"))
