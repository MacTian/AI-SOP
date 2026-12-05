"""Legacy administrator upgrade and recovery regressions."""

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


def _create_legacy_sqlite(
    path: Path,
    *,
    password: bytes = b"admin123",
) -> None:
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
        password_hash = bcrypt.hashpw(
            password,
            bcrypt.gensalt(),
        ).decode("utf-8")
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


def _env_for_db(tmp_path: Path, database: Path, **overrides) -> dict:
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update({
        "SOP_CAMERA_ENABLED": "false",
        "SOP_DATABASE_URL": f"sqlite:///{database}",
        "SOP_SOP_DIR": str(state / "sop"),
        "SOP_BINDINGS_PATH": str(state / "bindings.yaml"),
        "SOP_DEAD_LETTER_PATH": str(state / "dead.jsonl"),
        "SOP_SECRET_KEY": "legacy-admin-test-signing-key",
        "SOP_DEMO_MODE": "false",
        "SOP_INITIAL_ADMIN_PASSWORD": "",
        "SOP_ADMIN_RECOVERY_PASSWORD": "",
    })
    env.update({key: str(value) for key, value in overrides.items()})
    return env


def _run_app_script(env: dict, script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )


def test_legacy_default_admin_without_recovery_refuses_startup(tmp_path):
    database = tmp_path / "legacy.db"
    _create_legacy_sqlite(database)
    result = _run_app_script(
        _env_for_db(tmp_path, database),
        """
from fastapi.testclient import TestClient
from backend.main import app
with TestClient(app):
    pass
""",
    )

    assert result.returncode != 0
    assert "SOP_ADMIN_RECOVERY_PASSWORD" in result.stderr


def test_legacy_default_admin_recovery_requires_first_password_change(tmp_path):
    database = tmp_path / "legacy.db"
    _create_legacy_sqlite(database)
    result = _run_app_script(
        _env_for_db(
            tmp_path,
            database,
            SOP_ADMIN_RECOVERY_PASSWORD="Recovery-Only-Password-42",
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
            "legacy_flag": bool(user.legacy_default_password_detected),
            "token_version": user.token_version,
        }
    finally:
        db.close()
    default_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    recovery_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "Recovery-Only-Password-42"},
    )
    recovery_payload = recovery_login.json()
    recovery_headers = {
        "Authorization": f"Bearer {recovery_payload['access_token']}"
    }
    business_before = client.get("/api/sop/list", headers=recovery_headers)
    old_token = create_access_token({"sub": "admin", "role": "admin", "ver": 0})
    old_token_status = client.get(
        "/api/sop/list",
        headers={"Authorization": f"Bearer {old_token}"},
    ).status_code
    changed = client.post(
        "/api/auth/change-password",
        headers=recovery_headers,
        json={
            "current_password": "Recovery-Only-Password-42",
            "new_password": "Recovered-Admin-New-Password-42",
        },
    )
    old_after_change = client.get(
        "/api/sop/list",
        headers={"Authorization": f"Bearer {old_token}"},
    ).status_code
    new_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "Recovered-Admin-New-Password-42"},
    )
    new_business = client.get(
        "/api/sop/list",
        headers={
            "Authorization": f"Bearer {new_login.json()['access_token']}"
        },
    )
    print(json.dumps({
        "state": state,
        "default_login": default_login.status_code,
        "recovery_login": recovery_login.status_code,
        "recovery_must_change": recovery_payload.get("must_change_password"),
        "business_before": business_before.status_code,
        "old_token": old_token_status,
        "changed": changed.status_code,
        "old_after_change": old_after_change,
        "new_login": new_login.status_code,
        "new_business": new_business.status_code,
    }))
""",
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload == {
        "state": {
            "active": True,
            "must_change": True,
            "legacy_flag": False,
            "token_version": 2,
        },
        "default_login": 401,
        "recovery_login": 200,
        "recovery_must_change": True,
        "business_before": 403,
        "old_token": 401,
        "changed": 200,
        "old_after_change": 401,
        "new_login": 200,
        "new_business": 200,
    }


def test_legacy_demo_mode_can_use_documented_demo_password(tmp_path):
    database = tmp_path / "legacy-demo.db"
    _create_legacy_sqlite(database)
    result = _run_app_script(
        _env_for_db(
            tmp_path,
            database,
            SOP_DEMO_MODE="true",
        ),
        """
from fastapi.testclient import TestClient
from backend.main import app
with TestClient(app) as client:
    login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    print(login.status_code, login.json().get("must_change_password"))
""",
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "200 True"


def test_invalid_recovery_password_is_rejected(tmp_path):
    database = tmp_path / "legacy.db"
    _create_legacy_sqlite(database)

    for recovery_password in ("short", "admin123"):
        result = _run_app_script(
            _env_for_db(
                tmp_path,
                database,
                SOP_ADMIN_RECOVERY_PASSWORD=recovery_password,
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


def test_legacy_safe_admin_is_not_disabled(tmp_path):
    database = tmp_path / "legacy-safe.db"
    _create_legacy_sqlite(database, password=b"Safe-Admin-Password-42")
    result = _run_app_script(
        _env_for_db(tmp_path, database),
        """
from fastapi.testclient import TestClient
from backend.main import app
with TestClient(app) as client:
    login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "Safe-Admin-Password-42"},
    )
    print(login.status_code, login.json().get("must_change_password"))
""",
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "200 True"
