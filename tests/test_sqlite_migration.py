"""Tests for the SQLite → PostgreSQL data migration helper."""

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.migration import migrate_database
from backend.models.database import Base
from backend.models.record import OperationRecord
from backend.models.user import User


def _url(path) -> str:
    return f"sqlite:///{path}"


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
    target_url = _seed(tmp_path / "target.db")

    with pytest.raises(RuntimeError, match="not empty"):
        migrate_database(source_url, target_url)

    counts = migrate_database(source_url, target_url, dry_run=True)
    assert counts["users"] == 1

    target = create_engine(target_url)
    with target.connect() as connection:
        assert connection.execute(
            select(func.count()).select_from(User.__table__)
        ).scalar() == 1
