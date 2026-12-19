"""Copy AI SOP Monitor data from SQLite into a fresh PostgreSQL database."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select, text

from backend.models.audit import AuditEvent
from backend.models.alert import AlertRecord, AlertRuleRecord
from backend.models.integration_ack import IntegrationAck
from backend.models.media_ticket import MediaTicket
from backend.models.outbox import OutboxEvent
from backend.models.record import OperationRecord
from backend.models.user import User

TABLES = [
    User.__table__,
    OperationRecord.__table__,
    IntegrationAck.__table__,
    AuditEvent.__table__,
    MediaTicket.__table__,
    OutboxEvent.__table__,
    AlertRuleRecord.__table__,
    AlertRecord.__table__,
]


def migrate_database(
    source_url: str,
    target_url: str,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, int]:
    """Copy all application tables, preserving primary keys.

    The target must already be migrated with ``alembic upgrade head``.
    ``dry_run`` only counts source rows and never touches the target.
    ``force`` is retained for API compatibility but never clears or overwrites
    a non-empty target.
    """
    source = create_engine(source_url)
    rows_by_table: dict[str, list[dict]] = {}
    counts: dict[str, int] = {}
    for table in TABLES:
        with source.connect() as connection:
            rows = [
                _normalize_row(dict(row._mapping))
                for row in connection.execute(select(table))
            ]
        rows_by_table[table.name] = rows
        counts[table.name] = len(rows)

    if dry_run:
        return counts

    target = create_engine(target_url)
    from backend.models.database import _verify_alembic_revision

    _verify_alembic_revision(target)
    with target.connect() as connection:
        non_empty = [
            table.name
            for table in TABLES
            if connection.execute(
                select(func.count()).select_from(table)
            ).scalar()
        ]
    if non_empty:
        raise RuntimeError(
            "Target tables are not empty: "
            + ", ".join(non_empty)
            + ". Refusing to overwrite; back up and clear the target first. "
            "force=True does not clear tables."
        )

    with target.begin() as connection:
        for table in TABLES:
            rows = rows_by_table[table.name]
            if rows:
                connection.execute(table.insert(), rows)
        if target.dialect.name == "postgresql":
            _reset_postgres_sequences(connection)

    return counts


def _normalize_row(row: dict) -> dict:
    """Treat SQLite's naive datetimes as UTC before PostgreSQL insertion."""
    normalized = {}
    for key, value in row.items():
        if isinstance(value, datetime) and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        normalized[key] = value
    return normalized


def _reset_postgres_sequences(connection) -> None:
    """Advance sequences past explicit IDs copied from SQLite."""
    for table in TABLES:
        if "id" not in table.c:
            continue
        connection.execute(text(
            "SELECT setval("
            f"pg_get_serial_sequence('{table.name}', 'id'), "
            f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL"
            f") FROM {table.name}"
        ))
