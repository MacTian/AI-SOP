"""In-place SQLite upgrades from legacy schemas."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker


def test_v030_sqlite_media_tickets_gain_token_version_and_work(
    tmp_path,
    monkeypatch,
):
    from backend import media_auth
    from backend.models import database as db_module
    from backend.models.user import User

    path = tmp_path / "legacy-v030.db"
    legacy_engine = create_engine(
        f"sqlite:///{path}",
        connect_args={"check_same_thread": False},
    )
    with legacy_engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE media_tickets ("
            "token_hash VARCHAR NOT NULL PRIMARY KEY, "
            "user_id INTEGER NOT NULL, "
            "scope VARCHAR NOT NULL, "
            "resource VARCHAR NOT NULL, "
            "expires_at_epoch FLOAT NOT NULL, "
            "used_at_epoch FLOAT)"
        ))
        connection.execute(text(
            "CREATE INDEX ix_media_tickets_user_id ON media_tickets(user_id)"
        ))
        connection.execute(text(
            "INSERT INTO media_tickets "
            "(token_hash, user_id, scope, resource, expires_at_epoch, used_at_epoch) "
            "VALUES ('legacy-hash', 1, 'snapshot', 'default', 1.0, NULL)"
        ))

    session_factory = sessionmaker(
        bind=legacy_engine,
        autoflush=False,
        autocommit=False,
    )
    monkeypatch.setattr(db_module, "engine", legacy_engine)
    monkeypatch.setattr(db_module, "SessionLocal", session_factory)

    db_module.init_db()
    db_module.init_db()  # restart must remain idempotent

    with legacy_engine.connect() as connection:
        columns = {
            row[1]
            for row in connection.execute(
                text("PRAGMA table_info(media_tickets)")
            )
        }
        assert "token_version" in columns
        legacy_version = connection.execute(text(
            "SELECT token_version FROM media_tickets "
            "WHERE token_hash = 'legacy-hash'"
        )).scalar_one()
        assert legacy_version == 0

    db = session_factory()
    try:
        user = db.query(User).filter(User.username == "admin").one()
        user.must_change_password = False
        db.commit()
        ticket, _expires = media_auth.issue_media_ticket(
            db,
            user,
            scope="websocket",
            resource="ws",
        )
        db.commit()
        consumed = media_auth.consume_media_ticket(
            db,
            ticket,
            scope="websocket",
            resource="ws",
        )
        assert consumed is not None
        assert consumed.id == user.id
    finally:
        db.close()
        legacy_engine.dispose()


def test_v031_sqlite_acks_are_rebuilt_for_multiple_sinks(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    from backend.models import database as db_module
    from backend.models.integration_ack import IntegrationAck

    path = tmp_path / "legacy-v031.db"
    legacy_engine = create_engine(
        f"sqlite:///{path}",
        connect_args={"check_same_thread": False},
    )
    with legacy_engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE integration_acks ("
            "id INTEGER NOT NULL PRIMARY KEY, event_id VARCHAR NOT NULL, "
            "sink VARCHAR NOT NULL, status VARCHAR NOT NULL, detail JSON, "
            "created_at DATETIME, acked_at DATETIME)"
        ))
        connection.execute(text(
            "CREATE UNIQUE INDEX ix_integration_acks_event_id "
            "ON integration_acks (event_id)"
        ))
        connection.execute(text(
            "INSERT INTO integration_acks "
            "(event_id, sink, status) VALUES ('e1', 'opcua', 'acked')"
        ))
    session_factory = sessionmaker(bind=legacy_engine)
    monkeypatch.setattr(db_module, "engine", legacy_engine)
    monkeypatch.setattr(db_module, "SessionLocal", session_factory)
    db_module.init_db()

    db = session_factory()
    try:
        rows = db.query(IntegrationAck).filter_by(event_id="e1").all()
        assert [row.sink for row in rows] == ["opcua"]
        db.add(IntegrationAck(event_id="e1", sink="modbus", status="pending"))
        db.commit()
        assert db.query(IntegrationAck).filter_by(event_id="e1").count() == 2
    finally:
        db.close()
        legacy_engine.dispose()
