"""Short-lived single-use media ticket regressions."""

from __future__ import annotations

import pytest


def _issue_ticket(client, auth_headers, *, scope="websocket", resource="ws"):
    response = client.post(
        "/api/auth/media-ticket",
        headers=auth_headers,
        json={"scope": scope, "resource": resource},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_jwt_query_is_rejected_for_websocket(client, auth_headers):
    from starlette.websockets import WebSocketDisconnect

    token = auth_headers["Authorization"].split(" ", 1)[1]
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws?token={token}") as ws:
            ws.receive_text()

    assert exc_info.value.code == 4001


def test_jwt_query_is_rejected_for_snapshot(client, auth_headers):
    token = auth_headers["Authorization"].split(" ", 1)[1]

    response = client.get(f"/video/snapshot?token={token}")

    assert response.status_code == 401


def test_websocket_ticket_is_single_use(client, auth_headers):
    from starlette.websockets import WebSocketDisconnect

    issued = _issue_ticket(client, auth_headers)
    with client.websocket_connect(f"/ws?ticket={issued['ticket']}") as ws:
        ws.send_text("ping")
        assert ws.receive_json()["type"] == "pong"

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws?ticket={issued['ticket']}") as ws:
            ws.receive_text()
    assert exc_info.value.code == 4001


def test_media_ticket_scope_and_resource_cannot_be_cross_used(
    client,
    auth_headers,
):
    video_ticket = _issue_ticket(
        client,
        auth_headers,
        scope="video_stream",
        resource="camera-0",
    )
    from backend.api import video as video_api

    class FakeMultiCamera:
        def get_frame(self, camera_id):
            return None

    previous = video_api._multi_camera
    video_api.set_multi_camera(FakeMultiCamera())
    try:
        wrong_resource = client.get(
            f"/video/stream/camera-1?ticket={video_ticket['ticket']}"
        )
        wrong_scope = client.get(
            f"/video/snapshot?ticket={video_ticket['ticket']}&camera_id=camera-0"
        )
    finally:
        video_api.set_multi_camera(previous)

    assert wrong_resource.status_code == 401
    assert wrong_scope.status_code == 401


def test_media_ticket_expires(client, auth_headers, monkeypatch):
    from backend.config import settings

    monkeypatch.setattr(settings, "media_ticket_ttl_seconds", 0)
    issued = _issue_ticket(client, auth_headers)
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws?ticket={issued['ticket']}") as ws:
            ws.receive_text()
    assert exc_info.value.code == 4001
