"""Session revocation after connection and token-version semantics."""

from __future__ import annotations

import asyncio
from uuid import uuid4

from tests.helpers import (
    TEST_USER_INITIAL_PASSWORD,
    TEST_USER_PASSWORD,
    change_password,
    login,
)


def _create_ready_user(client, admin_headers, role="viewer"):
    username = f"session_{uuid4().hex[:8]}"
    created = client.post(
        "/api/auth/users",
        json={
            "username": username,
            "password": TEST_USER_INITIAL_PASSWORD,
            "role": role,
        },
        headers=admin_headers,
    )
    assert created.status_code == 200, created.text
    user = created.json()
    first = login(client, username, TEST_USER_INITIAL_PASSWORD)
    assert first.status_code == 200, first.text
    changed = change_password(
        client,
        first.json()["access_token"],
        TEST_USER_INITIAL_PASSWORD,
        TEST_USER_PASSWORD,
    )
    assert changed.status_code == 200, changed.text
    token = login(client, username, TEST_USER_PASSWORD).json()["access_token"]
    return user, username, {"Authorization": f"Bearer {token}"}


def test_reactivating_a_user_does_not_revive_the_old_token(
    client,
    auth_headers,
):
    user, username, old_headers = _create_ready_user(
        client,
        auth_headers,
        "viewer",
    )
    assert client.get("/api/auth/me", headers=old_headers).status_code == 200

    disabled = client.patch(
        f"/api/auth/users/{user['id']}",
        json={"is_active": False},
        headers=auth_headers,
    )
    assert disabled.status_code == 200, disabled.text
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401

    enabled = client.patch(
        f"/api/auth/users/{user['id']}",
        json={"is_active": True},
        headers=auth_headers,
    )
    assert enabled.status_code == 200, enabled.text
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401

    fresh = login(client, username, TEST_USER_PASSWORD)
    assert fresh.status_code == 200
    fresh_headers = {
        "Authorization": f"Bearer {fresh.json()['access_token']}"
    }
    assert client.get("/api/auth/me", headers=fresh_headers).status_code == 200


def test_role_change_revokes_tokens_issued_for_the_old_role(
    client,
    auth_headers,
):
    user, username, old_headers = _create_ready_user(
        client,
        auth_headers,
        "viewer",
    )

    changed = client.patch(
        f"/api/auth/users/{user['id']}",
        json={"role": "operator"},
        headers=auth_headers,
    )
    assert changed.status_code == 200, changed.text
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401

    fresh = login(client, username, TEST_USER_PASSWORD)
    assert fresh.status_code == 200
    fresh_headers = {
        "Authorization": f"Bearer {fresh.json()['access_token']}"
    }
    me = client.get("/api/auth/me", headers=fresh_headers)
    assert me.status_code == 200
    assert me.json()["role"] == "operator"


def test_websocket_manager_can_close_all_connections_for_one_user():
    from backend.api.ws import ConnectionManager

    class FakeWebSocket:
        def __init__(self):
            self.close_calls = []

        async def close(self, code=1000, reason=""):
            self.close_calls.append((code, reason))

    async def scenario():
        manager = ConnectionManager(queue_size=4, send_timeout=0.1)
        first = FakeWebSocket()
        second = FakeWebSocket()
        other_user = FakeWebSocket()
        await manager.connect(first, user_id=7, token_version=1)
        await manager.connect(second, user_id=7, token_version=1)
        await manager.connect(other_user, user_id=8, token_version=1)

        await manager.close_user(7, reason="User changed")

        assert manager.count == 1
        assert all(call[0] == 4001 for call in first.close_calls)
        assert all(call[0] == 4001 for call in second.close_calls)
        assert other_user.close_calls == []
        manager.disconnect(other_user)
        assert manager.count == 0

    asyncio.run(scenario())


def test_mjpeg_generator_stops_when_session_is_invalid(
    client,
    auth_headers,
    monkeypatch,
):
    from backend.api import video as video_api
    from backend.models.database import SessionLocal
    from backend.models.user import User

    user, _username, _headers = _create_ready_user(
        client,
        auth_headers,
        "viewer",
    )
    db = SessionLocal()
    try:
        row = db.get(User, user["id"])
        user_id = row.id
        old_version = int(row.token_version)
        row.is_active = False
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(video_api, "_capture", None)
    monkeypatch.setattr(video_api, "_media_revalidate_seconds", 0.0)
    monkeypatch.setattr(
        video_api,
        "_make_placeholder_frame",
        lambda **kwargs: b"jpeg",
    )

    async def first_chunk():
        generator = video_api.generate_mjpeg(
            user_id=user_id,
            token_version=old_version,
        )
        try:
            return await generator.__anext__()
        except StopAsyncIteration:
            return None

    assert asyncio.run(first_chunk()) is None


def test_unredeemed_media_ticket_is_invalid_after_password_change(
    client,
    auth_headers,
):
    _user, _username, old_headers = _create_ready_user(
        client,
        auth_headers,
        "viewer",
    )
    issued = client.post(
        "/api/auth/media-ticket",
        headers=old_headers,
        json={"scope": "snapshot", "resource": "default"},
    )
    assert issued.status_code == 200, issued.text
    ticket = issued.json()["ticket"]

    changed = change_password(
        client,
        old_headers["Authorization"].split(" ", 1)[1],
        TEST_USER_PASSWORD,
        "Test-User-Rotated-Password-99",
    )
    assert changed.status_code == 200, changed.text

    consumed = client.get(
        f"/video/snapshot?ticket={ticket}&camera_id=default"
    )
    assert consumed.status_code == 401
