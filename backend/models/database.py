"""SQLite database initialization and session management."""

from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base

from backend.config import settings


def _create_engine():
    """Create a SQLite- or PostgreSQL-compatible engine."""
    backend = make_url(settings.database_url).get_backend_name()
    if backend == "sqlite":
        return create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
        )
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


engine = _create_engine()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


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
        audit,
        integration_ack,
        media_ticket,
        outbox,
        user,
    )
    if engine.dialect.name != "sqlite":
        _verify_alembic_revision(engine)
        _seed_admin()
        return
    Base.metadata.create_all(bind=engine)
    _run_migrations()
    _seed_admin()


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
