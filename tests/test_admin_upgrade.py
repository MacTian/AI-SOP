"""Legacy administrator upgrade regressions."""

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


def _create_legacy_sqlite(path: Path) -> None:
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
                created_at DATETIME
            )
            """
        )
        password_hash = bcrypt.hashpw(
            b"admin123",
            bcrypt.gensalt(),
        ).decode("utf-8")
        connection.execute(
            """
            INSERT INTO users (
                id, username, hashed_password, role, is_active,
                must_change_password, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "admin",
                password_hash,
                "admin",
                1,
                0,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        connection.commit()
    finally:
        connection.close()


def test_legacy_sqlite_admin_is_forced_to_change_password(tmp_path):
    database = tmp_path / "legacy.db"
    _create_legacy_sqlite(database)
    state = tmp_path / "state"
    state.mkdir()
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
    })
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json
from fastapi.testclient import TestClient
from backend.main import app
from backend.models.database import SessionLocal
from backend.models.user import User

with TestClient(app) as client:
    login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    payload = login.json()
    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    me = client.get("/api/auth/me", headers=headers)
    db = SessionLocal()
    try:
        pre_change_flag = bool(
            db.query(User).filter_by(username="admin").one().must_change_password
        )
    finally:
        db.close()
    business = client.get("/api/sop/list", headers=headers)
    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "admin123",
            "new_password": "Legacy-Admin-New-Password-42",
        },
    )
    old_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    new_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "Legacy-Admin-New-Password-42"},
    )
    print(json.dumps({
        "login": login.status_code,
        "must_change": payload.get("must_change_password"),
        "pre_change_flag": pre_change_flag,
        "me": me.status_code,
        "business": business.status_code,
        "changed": changed.status_code,
        "old_login": old_login.status_code,
        "new_login": new_login.status_code,
    }))
""",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload == {
        "login": 200,
        "must_change": True,
        "pre_change_flag": True,
        "me": 200,
        "business": 403,
        "changed": 200,
        "old_login": 401,
        "new_login": 200,
    }

    connection = sqlite3.connect(database)
    try:
        value = connection.execute(
            "SELECT must_change_password FROM users WHERE username='admin'"
        ).fetchone()[0]
    finally:
        connection.close()
    assert bool(value) is False
