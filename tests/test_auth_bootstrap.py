"""Bootstrap administrator and forced-password-change regressions."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _run_app_script(tmp_path: Path, script: str, *, demo: bool) -> subprocess.CompletedProcess:
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    env = os.environ.copy()
    env.update({
        "SOP_CAMERA_ENABLED": "false",
        "SOP_DATABASE_URL": f"sqlite:///{tmp_path / 'bootstrap.db'}",
        "SOP_SOP_DIR": str(state_dir / "sop_definitions"),
        "SOP_BINDINGS_PATH": str(state_dir / "bindings.yaml"),
        "SOP_DEAD_LETTER_PATH": str(state_dir / "dead_letters.jsonl"),
        "SOP_SECRET_KEY": "bootstrap-test-signing-key-not-for-production",
        "SOP_INITIAL_ADMIN_PASSWORD": "",
        "SOP_DEMO_MODE": "true" if demo else "false",
    })
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_production_bootstrap_without_admin_password_fails(tmp_path):
    result = _run_app_script(
        tmp_path,
        """
from fastapi.testclient import TestClient
from backend.main import app

with TestClient(app):
    pass
""",
        demo=False,
    )

    assert result.returncode != 0
    assert "initial admin password" in (result.stderr + result.stdout).lower()


def test_demo_bootstrap_forces_password_change_and_retires_old_password(tmp_path):
    result = _run_app_script(
        tmp_path,
        """
import json
from fastapi.testclient import TestClient
from backend.main import app

with TestClient(app) as client:
    login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    initial = login.json()
    headers = {"Authorization": f"Bearer {initial['access_token']}"}
    blocked = client.get("/api/sop/list", headers=headers)
    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "admin123",
            "new_password": "Demo-Changed-Password-42",
        },
    )
    old_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    new_login = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "Demo-Changed-Password-42"},
    )
    print(json.dumps({
        "login_status": login.status_code,
        "must_change_password": initial.get("must_change_password"),
        "blocked_status": blocked.status_code,
        "changed_status": changed.status_code,
        "old_login_status": old_login.status_code,
        "new_login_status": new_login.status_code,
        "new_must_change_password": new_login.json().get("must_change_password"),
    }))
""",
        demo=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload == {
        "login_status": 200,
        "must_change_password": True,
        "blocked_status": 403,
        "changed_status": 200,
        "old_login_status": 401,
        "new_login_status": 200,
        "new_must_change_password": False,
    }


def test_docker_compose_does_not_hardcode_default_admin_password():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert "SOP_DEFAULT_ADMIN_PASSWORD=admin123" not in compose
