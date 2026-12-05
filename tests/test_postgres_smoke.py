"""Opt-in PostgreSQL smoke test (requires SOP_RUN_POSTGRES_TESTS=1)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("SOP_RUN_POSTGRES_TESTS") != "1",
    reason="PostgreSQL smoke test is opt-in",
)

ROOT = Path(__file__).resolve().parent.parent


def test_postgres_app_boots_and_authenticates():
    from fastapi.testclient import TestClient

    from backend.main import app
    from tests.helpers import login_admin

    with TestClient(app) as client:
        token = login_admin(client)

        assert client.get("/health").status_code == 200

        headers = {
            "Authorization": f"Bearer {token}"
        }
        users = client.get("/api/auth/users", headers=headers)
        assert users.status_code == 200
        assert any(
            user["username"] == "admin"
            for user in users.json()["users"]
        )

    # The Alembic baseline installs the PostgreSQL append-only trigger.
    from sqlalchemy import text

    from backend.models.database import SessionLocal

    db = SessionLocal()
    try:
        with pytest.raises(Exception):
            db.execute(text("UPDATE audit_events SET actor = 'tampered'"))
            db.commit()
        db.rollback()

        with pytest.raises(Exception):
            db.execute(text("DELETE FROM audit_events"))
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_postgres_concurrent_ack_is_idempotent():
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from backend.main import app
    from backend.models.database import SessionLocal
    from backend.models.integration_ack import IntegrationAck
    from tests.helpers import login_admin

    event_id = uuid4().hex
    with TestClient(app) as client:
        token = login_admin(client)
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "event_id": event_id,
            "sink": "opcua",
            "status": "acked",
            "detail": {},
        }

        def post_ack():
            return client.post(
                "/api/integrations/acks",
                headers=headers,
                json=payload,
            ).status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(lambda _index: post_ack(), range(8)))

    assert statuses == [200] * 8
    db = SessionLocal()
    try:
        assert db.query(IntegrationAck).filter_by(
            event_id=event_id
        ).count() == 1
    finally:
        db.close()


def test_postgres_0005_to_0006_locks_legacy_default_admin():
    import bcrypt
    from sqlalchemy import text

    from backend.models.database import SessionLocal
    from backend.models.user import User

    downgrade = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "downgrade",
            "0005_force_admin_password_reset",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert downgrade.returncode == 0, downgrade.stderr

    db = SessionLocal()
    try:
        legacy_hash = bcrypt.hashpw(
            b"admin123",
            bcrypt.gensalt(),
        ).decode("utf-8")
        db.execute(text(
            "UPDATE users SET hashed_password = :hash, "
            "is_active = true, must_change_password = false, "
            "token_version = 0 WHERE username = 'admin'"
        ), {"hash": legacy_hash})
        db.commit()
    finally:
        db.close()

    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert upgrade.returncode == 0, upgrade.stderr

    db = SessionLocal()
    try:
        admin = db.query(User).filter_by(username="admin").one()
        assert admin.is_active is False
        assert admin.must_change_password is True
        assert admin.legacy_default_password_detected is True
        assert admin.admin_recovery_required is False
        assert admin.token_version == 1
        version = db.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        assert version == "0007_admin_hash_integrity"
        admin.hashed_password = bcrypt.hashpw(
            b"Test-Admin-Initial-42",
            bcrypt.gensalt(),
        ).decode("utf-8")
        admin.is_active = True
        admin.must_change_password = True
        admin.legacy_default_password_detected = False
        admin.admin_recovery_required = False
        admin.token_version = 0
        db.commit()
    finally:
        db.close()


def test_postgres_0006_to_0007_flags_broken_admin_hash():
    import bcrypt
    from sqlalchemy import text

    from backend.config import settings
    from backend.models.database import SessionLocal, _recover_legacy_admin
    from backend.models.user import User

    downgrade = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "downgrade",
            "0006_legacy_admin_lockdown",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert downgrade.returncode == 0, downgrade.stderr

    db = SessionLocal()
    try:
        db.execute(text(
            "UPDATE users SET hashed_password = 'broken', "
            "is_active = true, must_change_password = false, "
            "token_version = 0, legacy_default_password_detected = false "
            "WHERE username = 'admin'"
        ))
        db.commit()
    finally:
        db.close()

    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert upgrade.returncode == 0, upgrade.stderr

    db = SessionLocal()
    try:
        admin = db.query(User).filter_by(username="admin").one()
        assert admin.is_active is False
        assert admin.must_change_password is True
        assert admin.admin_recovery_required is True
        assert admin.legacy_default_password_detected is False
        assert admin.token_version == 1
        version = db.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        assert version == "0007_admin_hash_integrity"
    finally:
        db.close()

    settings.admin_recovery_password = "Postgres-Hash-Recovery-Password-42"
    try:
        _recover_legacy_admin()
    finally:
        settings.admin_recovery_password = ""

    db = SessionLocal()
    try:
        admin = db.query(User).filter_by(username="admin").one()
        assert admin.is_active is True
        assert admin.must_change_password is True
        assert admin.admin_recovery_required is False
        assert admin.token_version == 2
        assert bcrypt.checkpw(
            b"Postgres-Hash-Recovery-Password-42",
            admin.hashed_password.encode("utf-8"),
        )
        admin.hashed_password = bcrypt.hashpw(
            b"Test-Admin-Initial-42",
            bcrypt.gensalt(),
        ).decode("utf-8")
        admin.is_active = True
        admin.must_change_password = True
        admin.legacy_default_password_detected = False
        admin.admin_recovery_required = False
        admin.token_version = 0
        db.commit()
    finally:
        db.close()
