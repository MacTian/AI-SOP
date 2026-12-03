"""Copy AI SOP Monitor data from SQLite into a fresh PostgreSQL database."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select, text

from backend.models.audit import AuditEvent
from backend.models.database import Base
from backend.models.integration_ack import IntegrationAck
from backend.models.record import OperationRecord
from backend.models.user import User

TABLES = [
    User.__table__,
    OperationRecord.__table__,
    IntegrationAck.__table__,
    AuditEvent.__table__,
]


def migrate_database(
    source_url: str,
    target_url: str,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, int]:
    """Copy all application tables, preserving primary keys.

    The target schema is created with the current metadata (equivalent to
    ``alembic upgrade head``). Refuses to write into non-empty tables unless
    ``force`` is set.
    """
    source = create_engine(source_url)
    target = create_engine(target_url)
    Base.metadata.create_all(bind=target)

    with target.connect() as connection:
        non_empty = [
            table.name
            for table in TABLES
            if connection.execute(
                select(func.count()).select_from(table)
            ).scalar()
        ]
    if non_empty and not force and not dry_run:
        raise RuntimeError(
            "Target tables are not empty: "
            + ", ".join(non_empty)
            + ". Use force=True only after clearing them."
        )

    counts: dict[str, int] = {}
    for table in TABLES:
        with source.connect() as connection:
            rows = [
                _normalize_row(dict(row._mapping))
                for row in connection.execute(select(table))
            ]
        counts[table.name] = len(rows)
        if rows and not dry_run:
            with target.begin() as connection:
                connection.execute(table.insert(), rows)

    if not dry_run and target.dialect.name == "postgresql":
        _reset_postgres_sequences(target)

    return counts


def _normalize_row(row: dict) -> dict:
    """Treat SQLite's naive datetimes as UTC before PostgreSQL insertion."""
    normalized = {}
    for key, value in row.items():
        if isinstance(value, datetime) and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        normalized[key] = value
    return normalized


def _reset_postgres_sequences(engine) -> None:
    """Advance sequences past explicit IDs copied from SQLite."""
    with engine.begin() as connection:
        for table in TABLES:
            connection.execute(text(
                "SELECT setval("
                f"pg_get_serial_sequence('{table.name}', 'id'), "
                f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL"
                f") FROM {table.name}"
            ))
