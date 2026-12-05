"""JWT version invalidation regressions."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi import HTTPException

from tests.helpers import (
    TEST_USER_INITIAL_PASSWORD,
    TEST_USER_PASSWORD,
    login,
)


def _create_ready_user(client, auth_headers, role="viewer"):
    username = f"token_user_{uuid4().hex[:8]}"
    created = client.post(
        "/api/auth/users",
        headers=auth_headers,
        json={
            "username": username,
            "password": TEST_USER_INITIAL_PASSWORD,
            "role": role,
        },
    )
    assert created.status_code == 200, created.text
    initial = login(client, username, TEST_USER_INITIAL_PASSWORD)
    assert initial.status_code == 200
    token = initial.json()["access_token"]
    changed = client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": TEST_USER_INITIAL_PASSWORD,
            "new_password": TEST_USER_PASSWORD,
        },
    )
    assert changed.status_code == 200, changed.text
    final_login = login(client, username, TEST_USER_PASSWORD)
    assert final_login.status_code == 200
    return username, final_login.json()["access_token"]


def test_self_password_change_revokes_old_jwt(client, auth_headers):
    username, old_token = _create_ready_user(client, auth_headers)
    old_headers = {"Authorization": f"Bearer {old_token}"}

    changed = client.post(
        "/api/auth/change-password",
        headers=old_headers,
        json={
            "current_password": TEST_USER_PASSWORD,
            "new_password": "Self-Changed-Password-42",
        },
    )
    assert changed.status_code == 200
    assert client.get("/api/sop/list", headers=old_headers).status_code == 401

    new_login = login(client, username, "Self-Changed-Password-42")
    assert new_login.status_code == 200
    assert client.get(
        "/api/sop/list",
        headers={
            "Authorization": f"Bearer {new_login.json()['access_token']}"
        },
    ).status_code == 200


def test_admin_password_reset_revokes_user_jwt(client, auth_headers):
    username, old_token = _create_ready_user(client, auth_headers)
    user = client.get("/api/auth/users", headers=auth_headers).json()["users"]
    user_id = next(item["id"] for item in user if item["username"] == username)

    reset = client.patch(
        f"/api/auth/users/{user_id}",
        headers=auth_headers,
        json={"password": "Admin-Reset-Password-42"},
    )
    assert reset.status_code == 200
    assert client.get(
        "/api/sop/list",
        headers={"Authorization": f"Bearer {old_token}"},
    ).status_code == 401
    assert login(client, username, "Admin-Reset-Password-42").status_code == 200


def test_token_version_is_persisted_for_fresh_request_contexts(
    client,
    auth_headers,
):
    username, old_token = _create_ready_user(client, auth_headers)
    user = client.get("/api/auth/users", headers=auth_headers).json()["users"]
    user_id = next(item["id"] for item in user if item["username"] == username)
    reset = client.patch(
        f"/api/auth/users/{user_id}",
        headers=auth_headers,
        json={"password": "Restart-Reset-Password-42"},
    )
    assert reset.status_code == 200

    from backend.api.auth import _get_user_from_token
    from backend.models.database import SessionLocal
    from backend.models.user import User

    db = SessionLocal()
    try:
        persisted = db.query(User).filter_by(username=username).one()
        assert persisted.token_version == 2
    finally:
        db.close()

    db = SessionLocal()
    try:
        with pytest.raises(HTTPException) as exc_info:
            _get_user_from_token(old_token, db)
        assert exc_info.value.status_code == 401
    finally:
        db.close()
    assert login(
        client,
        username,
        "Restart-Reset-Password-42",
    ).status_code == 200
