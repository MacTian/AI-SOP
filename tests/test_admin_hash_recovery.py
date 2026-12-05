"""Recovery tests for legacy administrators with corrupt bcrypt hashes."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import bcrypt


ROOT = Path(__file__).resolve().parent.parent


def _create_broken_admin_sqlite(path: Path, password_hash: str = "broken") -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username VARCHAR NOT NULL UNIQUE,
                hashed_password VARCHAR NOT NULL,
                role VARCHAR,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                must_change_password BOOLEAN NOT NULL DEFAULT 0,
                token_version INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME
            )
            """
        )
        connection.execute(
            """
            INSERT INTO users (
                id, username, hashed_password, role, is_active,
                must_change_password, token_version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "admin",
                password_hash,
                "admin",
                1,
                0,
                0,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        connection.commit()
    finally:
        connection.close()


def _env(tmp_path: Path, database: Path, **overrides) -> dict:
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update({
        "SOP_CAMERA_ENABLED": "false",
        "SOP_DATABASE_URL": f"sqlite:///{database}",
        "SOP_SOP_DIR": str(state / "sop"),
        "SOP_BINDINGS_PATH": str(state / "bindings.yaml"),
        "SOP_DEAD_LETTER_PATH": str(state / "dead.jsonl"),
        "SOP_SECRET_KEY": "admin-hash-recovery-signing-key",
        "SOP_DEMO_MODE": "false",
        "SOP_INITIAL_ADMIN_PASSWORD": "",
        "SOP_ADMIN_RECOVERY_PASSWORD": "",
    })
    env.update({key: str(value) for key, value in overrides.items()})
    return env


def _run(env: dict, script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )


def test_broken_hash_without_recovery_refuses_startup(tmp_path):
    database = tmp_path / "broken.db"
    _create_broken_admin_sqlite(database)

    result = _run(
        _env(tmp_path, database),
        """
from fastapi.testclient import TestClient
from backend.main import app
with TestClient(app):
    pass
""",
    )

    assert result.returncode != 0
    assert "SOP_ADMIN_RECOVERY_PASSWORD" in result.stderr


def test_broken_hash_recovery_requires_first_password_change(tmp_path):
    database = tmp_path / "broken.db"
    _create_broken_admin_sqlite(database)
    result = _run(
        _env(
            tmp_path,
            database,
            SOP_ADMIN_RECOVERY_PASSWORD="Hash-Recovery-Password-42",
        ),
        """
import json
from fastapi.testclient import TestClient
from backend.api.auth import create_access_token
from backend.main import app
from backend.models.database import SessionLocal
from backend.models.user import User

with TestClient(app) as client:
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(username="admin").one()
        state = {
            "active": bool(user.is_active),
            "must_change": bool(user.must_change_password),
            "recovery_required": bool(user.admin_recovery_required),
            "token_version": user.token_version,
        }
    finally:
        db.close()

    old_token = create_access_token({"sub": "admin", "role": "admin", "ver": 0})
    old_before = client.get(
        "/api/sop/list",
        headers={"Authorization": f"Bearer {old_token}"},
    ).status_code
    default_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    login = client.post(
        "/api/auth/login",
        data={
            "username": "admin",
            "password": "Hash-Recovery-Password-42",
        },
    )
    payload = login.json()
    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    business_before = client.get("/api/sop/list", headers=headers).status_code
    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "Hash-Recovery-Password-42",
            "new_password": "Final-Hash-Recovery-Password-42",
        },
    )
    old_after = client.get(
        "/api/sop/list",
        headers={"Authorization": f"Bearer {old_token}"},
    ).status_code
    new_login = client.post(
        "/api/auth/login",
        data={
            "username": "admin",
            "password": "Final-Hash-Recovery-Password-42",
        },
    )
    new_business = client.get(
        "/api/sop/list",
        headers={
            "Authorization": f"Bearer {new_login.json()['access_token']}"
        },
    ).status_code
    print(json.dumps({
        "state": state,
        "old_before": old_before,
        "default_login": default_login.status_code,
        "login": login.status_code,
        "must_change": payload.get("must_change_password"),
        "business_before": business_before,
        "changed": changed.status_code,
        "old_after": old_after,
        "new_login": new_login.status_code,
        "new_business": new_business,
    }))
""",
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload == {
        "state": {
            "active": True,
            "must_change": True,
            "recovery_required": False,
            "token_version": 2,
        },
        "old_before": 401,
        "default_login": 401,
        "login": 200,
        "must_change": True,
        "business_before": 403,
        "changed": 200,
        "old_after": 401,
        "new_login": 200,
        "new_business": 200,
    }


def test_broken_hash_recovery_is_idempotent_across_restart(tmp_path):
    database = tmp_path / "broken.db"
    _create_broken_admin_sqlite(database)
    env = _env(
        tmp_path,
        database,
        SOP_ADMIN_RECOVERY_PASSWORD="Hash-Recovery-Password-42",
    )
    first = _run(
        env,
        """
from fastapi.testclient import TestClient
from backend.main import app
with TestClient(app):
    pass
""",
    )
    assert first.returncode == 0, first.stderr
    second = _run(
        env,
        """
from fastapi.testclient import TestClient
from backend.main import app
from backend.models.database import SessionLocal
from backend.models.user import User
with TestClient(app):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(username="admin").one()
        print(user.token_version, bool(user.admin_recovery_required), bool(user.is_active))
    finally:
        db.close()
""",
    )
    assert second.returncode == 0, second.stderr
    assert second.stdout.strip().splitlines()[-1] == "2 False True"


def test_invalid_recovery_password_is_rejected_for_broken_hash(tmp_path):
    database = tmp_path / "broken.db"
    _create_broken_admin_sqlite(database)
    for password in ("short", "admin123"):
        result = _run(
            _env(
                tmp_path,
                database,
                SOP_ADMIN_RECOVERY_PASSWORD=password,
            ),
            """
from fastapi.testclient import TestClient
from backend.main import app
with TestClient(app):
    pass
""",
        )
        assert result.returncode != 0
        assert "SOP_ADMIN_RECOVERY_PASSWORD" in result.stderr


def test_healthy_admin_hash_is_not_disabled(tmp_path):
    database = tmp_path / "healthy.db"
    password = b"Healthy-Admin-Password-42"
    _create_broken_admin_sqlite(
        database,
        password_hash=bcrypt.hashpw(password, bcrypt.gensalt()).decode("utf-8"),
    )
    result = _run(
        _env(tmp_path, database),
        """
from fastapi.testclient import TestClient
from backend.main import app
from backend.models.database import SessionLocal
from backend.models.user import User

with TestClient(app) as client:
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(username="admin").one()
        state = (
            bool(user.is_active),
            bool(user.admin_recovery_required),
            user.token_version,
        )
    finally:
        db.close()
    login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "Healthy-Admin-Password-42"},
    )
    print(
        login.status_code,
        login.json().get("must_change_password"),
        *state,
    )
""",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "200 True True False 0"
