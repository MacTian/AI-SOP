"""Tests for the SQLite → PostgreSQL data migration helper."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.migration import migrate_database
from backend.models.alert import AlertRecord, AlertRuleRecord
from backend.models.audit import AuditEvent
from backend.models.database import Base
from backend.models.integration_ack import IntegrationAck
from backend.models.media_ticket import MediaTicket
from backend.models.outbox import OutboxEvent
from backend.models.record import OperationRecord
from backend.models.user import User


ROOT = Path(__file__).resolve().parent.parent


def _url(path) -> str:
    return f"sqlite:///{path}"


def _alembic_upgrade(path) -> None:
    """Create a real Alembic-head target schema before copying data."""
    env = os.environ.copy()
    env["SOP_DATABASE_URL"] = _url(path)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr


def _seed(path) -> str:
    url = _url(path)
    engine = create_engine(url)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(
            User(username="alice", hashed_password="x", role="operator")
        )
        session.add(
            OperationRecord(
                camera_id="camera-0",
                sop_id="sop-1",
                step_id="step-1",
                step_name="Step",
                status="completed",
                confidence=0.9,
                details={"ok": True},
            )
        )
        session.commit()
    finally:
        session.close()
    return url


def test_migrate_database_copies_rows_and_ids(tmp_path):
    source_url = _seed(tmp_path / "source.db")
    target_path = tmp_path / "target.db"
    _alembic_upgrade(target_path)

    counts = migrate_database(source_url, _url(target_path))

    assert counts["users"] == 1
    assert counts["operation_records"] == 1

    target = create_engine(_url(target_path))
    with target.connect() as connection:
        users = connection.execute(select(User.__table__)).mappings().all()
        records = connection.execute(
            select(OperationRecord.__table__)
        ).mappings().all()

    assert users[0]["username"] == "alice"
    assert users[0]["id"] == 1
    assert records[0]["sop_id"] == "sop-1"
    assert records[0]["details"] == {"ok": True}


def test_migration_normalizes_naive_datetimes_as_utc():
    from datetime import datetime, timezone

    from backend.migration import _normalize_row

    row = _normalize_row({
        "timestamp": datetime(2026, 1, 1, 12, 0, 0),
        "value": 1,
    })

    assert row["timestamp"].tzinfo == timezone.utc
    assert row["value"] == 1


def test_migrate_database_refuses_non_empty_target(tmp_path):
    source_url = _seed(tmp_path / "source.db")
    target_path = tmp_path / "target.db"
    _alembic_upgrade(target_path)
    target_url = _url(target_path)
    target = create_engine(target_url)
    Base.metadata.create_all(bind=target)
    target_session = sessionmaker(bind=target)()
    try:
        target_session.add(
            User(username="existing", hashed_password="x", role="operator")
        )
        target_session.commit()
    finally:
        target_session.close()

    with pytest.raises(RuntimeError, match="not empty"):
        migrate_database(source_url, target_url)
    with pytest.raises(RuntimeError, match="not empty"):
        migrate_database(source_url, target_url, force=True)

    counts = migrate_database(source_url, target_url, dry_run=True)
    assert counts["users"] == 1

    with target.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(User.__table__)
        ).scalar() == 1


def test_migrate_database_copies_outbox_alert_and_ticket_state(tmp_path):
    url = _url(tmp_path / "source.db")
    engine = create_engine(url)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(User(username="alice", hashed_password="x", role="operator"))
        session.flush()
        session.add(IntegrationAck(event_id="ack-1", sink="opcua", status="acked"))
        session.add(AuditEvent(
            actor="admin",
            action="test",
            target="x",
            payload={"ok": True},
            prev_hash="",
            hash="h1",
        ))
        session.add(OutboxEvent(
            event_id="out-1",
            event_type="sop_event",
            payload={"status": "completed"},
            status="pending",
            attempt_count=0,
            next_attempt_epoch=1.0,
            created_at_epoch=1.0,
        ))
        session.add(AlertRuleRecord(
            sop_id="assembly",
            step_id="s1",
            level="error",
            escalation_count=4,
            cooldown=9,
        ))
        session.add(AlertRecord(
            alert_id="alert-1",
            level="error",
            sop_id="assembly",
            step_id="s1",
            step_name="Step 1",
            message="boom",
            camera_id="camera-0",
            details={"x": 1},
            repeat_count=2,
            acknowledged=True,
        ))
        session.add(MediaTicket(
            token_hash="ticket-hash",
            user_id=1,
            scope="websocket",
            resource="ws",
            expires_at_epoch=2.0,
        ))
        session.commit()
    finally:
        session.close()

    target_path = tmp_path / "target.db"
    _alembic_upgrade(target_path)
    counts = migrate_database(url, _url(target_path))

    assert counts["outbox_events"] == 1
    assert counts["alert_rules"] == 1
    assert counts["alerts"] == 1
    assert counts["media_tickets"] == 1
    target = create_engine(_url(target_path))
    with target.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(OutboxEvent.__table__)
        ).scalar() == 1
        alert = connection.execute(select(AlertRecord.__table__)).mappings().one()
        assert alert["alert_id"] == "alert-1"
        assert alert["acknowledged"] in (True, 1)
        assert connection.execute(
            select(func.count()).select_from(AlertRuleRecord.__table__)
        ).scalar() == 1
        assert connection.execute(
            select(func.count()).select_from(MediaTicket.__table__)
        ).scalar() == 1


def test_dry_run_does_not_create_or_modify_target(tmp_path):
    source_url = _seed(tmp_path / "source.db")
    target_path = tmp_path / "never-created.db"

    counts = migrate_database(source_url, _url(target_path), dry_run=True)

    assert counts["users"] == 1
    assert not target_path.exists()


def test_migration_requires_alembic_head_target(tmp_path):
    source_url = _seed(tmp_path / "source.db")
    target_path = tmp_path / "unversioned.db"
    target = create_engine(_url(target_path))
    Base.metadata.create_all(bind=target)

    with pytest.raises(RuntimeError, match="Alembic"):
        migrate_database(source_url, _url(target_path))

    with target.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(User.__table__)
        ).scalar() == 0


def test_migration_cli_and_runbook_do_not_promise_force_overwrite():
    root = Path(__file__).resolve().parent.parent
    script = (root / "scripts" / "migrate_sqlite_to_postgres.py").read_text(
        encoding="utf-8"
    )
    runbook = (
        root / "docs" / "deployment" / "postgres-migration.md"
    ).read_text(encoding="utf-8")

    assert "Write even when target tables already contain rows" not in script
    assert "or use `--force`" not in runbook
    assert "non-empty" in runbook.lower()
