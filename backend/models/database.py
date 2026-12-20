"""SQLite database initialization and session management."""

from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base

from backend.config import settings


def _create_engine():
    """Create a SQLite- or PostgreSQL-compatible engine."""
    backend = make_url(settings.database_url).get_backend_name()
    if backend == "sqlite":
        sqlite_engine = create_engine(
            settings.database_url,
            connect_args={
                "check_same_thread": False,
                "timeout": 30,
            },
        )

        @event.listens_for(sqlite_engine, "connect")
        def _configure_sqlite_connection(dbapi_connection, _connection_record):
            # Per-connection safety only. Switching journal mode takes a write
            # lock, so WAL is enabled once in init_db before worker threads.
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA busy_timeout=30000")
                cursor.execute("PRAGMA synchronous=NORMAL")
            finally:
                cursor.close()

        return sqlite_engine
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


engine = _create_engine()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

_BCRYPT_INTEGRITY_PROBE = b"admin-hash-integrity-probe"


def _is_valid_bcrypt_hash(value) -> bool:
    """Return whether a stored password hash can be parsed by bcrypt."""
    import bcrypt

    try:
        if isinstance(value, str):
            encoded = value.encode("utf-8")
        elif isinstance(value, (bytes, bytearray)):
            encoded = bytes(value)
        else:
            return False
        if not encoded:
            return False
        bcrypt.checkpw(_BCRYPT_INTEGRITY_PROBE, encoded)
        return True
    except Exception:
        return False


def get_db():
    """FastAPI dependency that provides a DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables defined via Base metadata."""
    # Import all models so they register with Base
    from backend.models import (  # noqa: F401
        alert,
        audit,
        bridge_consumer,
        integration_ack,
        media_ticket,
        outbox,
        sop_run,
        user,
    )
    if engine.dialect.name != "sqlite":
        _verify_alembic_revision(engine)
        _recover_legacy_admin()
        _seed_admin()
        _ensure_active_admin()
        return
    # WAL lets readers (status polling/API) continue while terminal records,
    # alert state, and Outbox rows are committed by workers.
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        connection.commit()
    Base.metadata.create_all(bind=engine)
    _run_migrations()
    _recover_legacy_admin()
    _seed_admin()
    _ensure_active_admin()


def _verify_alembic_revision(connectable=None) -> None:
    """Fail startup unless the schema is at the single Alembic head."""
    root = Path(__file__).resolve().parents[2]
    config = AlembicConfig(str(root / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    heads = set(script.get_heads())
    if len(heads) != 1:
        raise RuntimeError(
            f"Expected exactly one Alembic head, found {sorted(heads)}"
        )
    expected = next(iter(heads))
    bind = connectable or engine
    try:
        with bind.connect() as connection:
            row = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).first()
    except Exception as exc:
        raise RuntimeError(
            "Database has no valid Alembic revision; run 'alembic upgrade head'"
        ) from exc
    current = row[0] if row else None
    if current != expected:
        raise RuntimeError(
            "Database Alembic revision is not current: "
            f"expected {expected}, found {current}"
        )


def _run_migrations():
    """Apply SQLite column additions and audit immutability triggers."""
    import logging
    logger = logging.getLogger(__name__)

    if engine.dialect.name != "sqlite":
        # PostgreSQL deployments are expected to manage schema separately.
        return

    with engine.connect() as conn:
        # Check operation_records columns added after the initial schema.
        try:
            result = conn.execute(text("PRAGMA table_info(operation_records)"))
            columns = {row[1] for row in result}
            if "screenshot_path" not in columns:
                conn.execute(text("ALTER TABLE operation_records ADD COLUMN screenshot_path VARCHAR"))
                conn.commit()
                logger.info("Migration: added screenshot_path column to operation_records")
            if "camera_id" not in columns:
                conn.execute(text(
                    "ALTER TABLE operation_records "
                    "ADD COLUMN camera_id VARCHAR NOT NULL DEFAULT 'default'"
                ))
                conn.commit()
                logger.info("Migration: added camera_id column to operation_records")
        except Exception as e:
            logger.debug(f"Migration check skipped: {e}")

        # Existing v0.3.0 SQLite databases predate the token_version binding
        # on media tickets. A failed upgrade here would break media auth,
        # so surface the error instead of silently continuing.
        media_columns = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(media_tickets)"))
        }
        if "token_version" not in media_columns:
            conn.execute(text(
                "ALTER TABLE media_tickets "
                "ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"
            ))
            conn.commit()
            logger.info(
                "Migration: added token_version column to media_tickets"
            )

        ack_indexes = conn.execute(
            text("PRAGMA index_list(integration_acks)")
        ).fetchall()
        legacy_ack_unique = any(
            row[1] == "ix_integration_acks_event_id" and bool(row[2])
            for row in ack_indexes
        )
        if legacy_ack_unique:
            conn.execute(text(
                "ALTER TABLE integration_acks RENAME TO integration_acks_v031"
            ))
            conn.execute(text(
                "CREATE TABLE integration_acks ("
                "id INTEGER NOT NULL PRIMARY KEY, "
                "event_id VARCHAR NOT NULL, "
                "sink VARCHAR NOT NULL, "
                "status VARCHAR NOT NULL, "
                "detail JSON, "
                "created_at DATETIME, "
                "acked_at DATETIME, "
                "CONSTRAINT uq_integration_ack_event_sink "
                "UNIQUE (event_id, sink))"
            ))
            conn.execute(text(
                "INSERT INTO integration_acks "
                "(id, event_id, sink, status, detail, created_at, acked_at) "
                "SELECT id, event_id, sink, status, detail, created_at, acked_at "
                "FROM integration_acks_v031"
            ))
            conn.execute(text("DROP TABLE integration_acks_v031"))
            conn.execute(text(
                "CREATE INDEX ix_integration_acks_id "
                "ON integration_acks (id)"
            ))
            conn.execute(text(
                "CREATE INDEX ix_integration_acks_event_id "
                "ON integration_acks (event_id)"
            ))
            conn.commit()
            logger.info(
                "Migration: rebuilt integration_acks with (event_id, sink) uniqueness"
            )

        try:
            result = conn.execute(text("PRAGMA table_info(users)"))
            columns = {row[1] for row in result}
            if "is_active" not in columns:
                conn.execute(text(
                    "ALTER TABLE users "
                    "ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"
                ))
                conn.commit()
                logger.info("Migration: added is_active column to users")
            if "must_change_password" not in columns:
                conn.execute(text(
                    "ALTER TABLE users "
                    "ADD COLUMN must_change_password "
                    "BOOLEAN NOT NULL DEFAULT 0"
                ))
                conn.commit()
                logger.info(
                    "Migration: added must_change_password column to users"
                )
            if "token_version" not in columns:
                conn.execute(text(
                    "ALTER TABLE users "
                    "ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"
                ))
                conn.commit()
                logger.info("Migration: added token_version column to users")
            if "legacy_default_password_detected" not in columns:
                conn.execute(text(
                    "ALTER TABLE users "
                    "ADD COLUMN legacy_default_password_detected "
                    "BOOLEAN NOT NULL DEFAULT 0"
                ))
                conn.commit()
                logger.info(
                    "Migration: added legacy_default_password_detected "
                    "column to users"
                )
            if "admin_recovery_required" not in columns:
                conn.execute(text(
                    "ALTER TABLE users "
                    "ADD COLUMN admin_recovery_required "
                    "BOOLEAN NOT NULL DEFAULT 0"
                ))
                conn.commit()
                logger.info(
                    "Migration: added admin_recovery_required column to users"
                )
        except Exception as e:
            logger.debug(f"User migration check skipped: {e}")

        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS app_migrations ("
            "name VARCHAR PRIMARY KEY, "
            "applied_at DATETIME NOT NULL"
            ")"
        ))
        applied = conn.execute(
            text(
                "SELECT 1 FROM app_migrations "
                "WHERE name = '0005_force_admin_password_reset'"
            )
        ).first()
        if applied is None:
            conn.execute(text(
                "UPDATE users SET must_change_password = 1 "
                "WHERE username = 'admin'"
            ))
            conn.execute(text(
                "INSERT INTO app_migrations (name, applied_at) "
                "VALUES ('0005_force_admin_password_reset', CURRENT_TIMESTAMP)"
            ))
            conn.commit()
            logger.info(
                "Security migration: forced legacy admin password reset"
            )

        applied_0006 = conn.execute(
            text(
                "SELECT 1 FROM app_migrations "
                "WHERE name = '0006_legacy_admin_lockdown'"
            )
        ).first()
        if applied_0006 is None:
            import bcrypt
            admin_rows = conn.execute(text(
                "SELECT id, hashed_password FROM users "
                "WHERE username = 'admin'"
            )).fetchall()
            for admin_row in admin_rows:
                try:
                    matches = bcrypt.checkpw(
                        b"admin123",
                        str(admin_row.hashed_password).encode("utf-8"),
                    )
                except (TypeError, ValueError):
                    matches = False
                if matches:
                    conn.execute(
                        text(
                            "UPDATE users SET is_active = 0, "
                            "must_change_password = 1, "
                            "token_version = token_version + 1, "
                            "legacy_default_password_detected = 1 "
                            "WHERE id = :user_id"
                        ),
                        {"user_id": admin_row.id},
                    )
            conn.execute(text(
                "INSERT INTO app_migrations (name, applied_at) "
                "VALUES ('0006_legacy_admin_lockdown', "
                "CURRENT_TIMESTAMP)"
            ))
            conn.commit()
            logger.info(
                "Security migration: locked down legacy default admin"
            )

        applied_0007 = conn.execute(
            text(
                "SELECT 1 FROM app_migrations "
                "WHERE name = '0007_admin_hash_integrity'"
            )
        ).first()
        if applied_0007 is None:
            admin_rows = conn.execute(text(
                "SELECT id, hashed_password FROM users "
                "WHERE username = 'admin'"
            )).fetchall()
            for admin_row in admin_rows:
                if not _is_valid_bcrypt_hash(admin_row.hashed_password):
                    conn.execute(
                        text(
                            "UPDATE users SET is_active = 0, "
                            "must_change_password = 1, "
                            "token_version = token_version + 1, "
                            "admin_recovery_required = 1 "
                            "WHERE id = :user_id"
                        ),
                        {"user_id": admin_row.id},
                    )
            conn.execute(text(
                "INSERT INTO app_migrations (name, applied_at) "
                "VALUES ('0007_admin_hash_integrity', CURRENT_TIMESTAMP)"
            ))
            conn.commit()
            logger.info(
                "Security migration: checked administrator hash integrity"
            )

        try:
            conn.execute(text(
                "CREATE TRIGGER IF NOT EXISTS audit_events_no_update "
                "BEFORE UPDATE ON audit_events BEGIN "
                "SELECT RAISE(ABORT, 'audit_events is append-only'); END"
            ))
            conn.execute(text(
                "CREATE TRIGGER IF NOT EXISTS audit_events_no_delete "
                "BEFORE DELETE ON audit_events BEGIN "
                "SELECT RAISE(ABORT, 'audit_events is append-only'); END"
            ))
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ix_audit_events_prev_hash ON audit_events (prev_hash)"
            ))
            conn.commit()
        except Exception as e:
            logger.debug(f"Audit trigger setup skipped: {e}")


def _seed_admin():
    """Create default admin user if no users exist."""
    import logging
    import bcrypt

    logger = logging.getLogger(__name__)

    from backend.models.user import User

    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            password = settings.initial_admin_password.strip()
            if not password:
                if not settings.demo_mode:
                    raise RuntimeError(
                        "Initial admin password is required. Set "
                        "SOP_INITIAL_ADMIN_PASSWORD before first startup, "
                        "or explicitly enable SOP_DEMO_MODE for a demo."
                    )
                password = "admin123"
            if password == "admin123" and not settings.demo_mode:
                raise RuntimeError(
                    "The demo admin password is forbidden in production. "
                    "Set SOP_INITIAL_ADMIN_PASSWORD."
                )
            hashed = bcrypt.hashpw(
                password.encode("utf-8"),
                bcrypt.gensalt()
            ).decode("utf-8")
            admin = User(
                username="admin",
                hashed_password=hashed,
                role="admin",
                must_change_password=True,
                admin_recovery_required=False,
            )
            db.add(admin)
            db.commit()
            logger.info("Seeded default admin user (admin)")
    except Exception as e:
        db.rollback()
        logger.error("Admin bootstrap failed: %s", e)
        raise
    finally:
        db.close()


def _has_valid_active_admin(db) -> bool:
    """Return whether any active admin has a structurally valid hash."""
    from backend.models.user import User

    admins = (
        db.query(User)
        .filter(
            User.role == "admin",
            User.is_active.is_(True),
        )
        .all()
    )
    return any(
        _is_valid_bcrypt_hash(user.hashed_password)
        for user in admins
    )


def _recover_legacy_admin():
    """Recover an explicitly flagged legacy admin, or fail closed."""
    import logging
    import bcrypt

    logger = logging.getLogger(__name__)
    from backend.models.user import User

    db = SessionLocal()
    try:
        flagged = (
            db.query(User)
            .filter(
                User.legacy_default_password_detected.is_(True)
                | User.admin_recovery_required.is_(True)
            )
            .all()
        )
        if not flagged:
            return

        if settings.demo_mode:
            legacy_users = [
                user
                for user in flagged
                if user.legacy_default_password_detected
            ]
            for user in legacy_users:
                user.is_active = True
                user.must_change_password = True
                user.token_version = int(user.token_version or 0) + 1
                user.legacy_default_password_detected = False
            db.commit()
            if legacy_users:
                logger.warning(
                    "Demo mode re-enabled a legacy default admin; "
                    "production must set SOP_ADMIN_RECOVERY_PASSWORD"
                )
            flagged = [
                user
                for user in flagged
                if user.admin_recovery_required
            ]
            if not flagged:
                return

        recovery_password = settings.admin_recovery_password.strip()
        if not recovery_password:
            message = (
                "An administrator requires credential recovery and has "
                "been disabled. Set SOP_ADMIN_RECOVERY_PASSWORD to recover it."
            )
            if not _has_valid_active_admin(db):
                raise RuntimeError(message)
            logger.error(message)
            return

        minimum_length = max(12, int(settings.password_min_length))
        if (
            len(recovery_password) < minimum_length
            or recovery_password == "admin123"
        ):
            raise RuntimeError(
                "SOP_ADMIN_RECOVERY_PASSWORD must be at least "
                f"{minimum_length} characters and must not "
                "be admin123"
            )

        recovery_hash = bcrypt.hashpw(
            recovery_password.encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8")
        for user in flagged:
            user.hashed_password = recovery_hash
            user.is_active = True
            user.must_change_password = True
            user.token_version = int(user.token_version or 0) + 1
            user.legacy_default_password_detected = False
            user.admin_recovery_required = False
        db.commit()
        logger.warning(
            "Recovered administrator with configured recovery password; "
            "first login still requires password change"
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _ensure_active_admin():
    """Refuse to run without an enabled admin with a usable password hash."""
    db = SessionLocal()
    try:
        if not _has_valid_active_admin(db):
            raise RuntimeError(
                "No active administrator with a valid password hash is "
                "available. Configure SOP_ADMIN_RECOVERY_PASSWORD for "
                "administrator recovery."
            )
    finally:
        db.close()
