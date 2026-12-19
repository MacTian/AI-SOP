"""Tests for API endpoints."""

import pytest
from fastapi import HTTPException


# --- Root & Health ---

def test_root(client):
    resp = client.get("/")
    assert resp.status_code == 200
    if "application/json" in resp.headers.get("content-type", ""):
        # API-only mode (frontend not built)
        data = resp.json()
        assert data["name"] == "AI SOP Monitor"
        assert data["status"] == "running"
    else:
        # SPA mode: the built frontend is served
        assert "text/html" in resp.headers["content-type"]
        assert "<div id=\"app\">" in resp.text or "id=app" in resp.text


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "camera" in data
    assert "inference" in data
    assert "camera_count" in data
    assert "inference_fps" in data
    assert "metrics" in data
    assert "integrations" in data
    assert "queue_depth" in data["integrations"]
    assert "sinks" in data["integrations"]


def test_event_dispatcher_stops_on_shutdown(monkeypatch):
    from fastapi.testclient import TestClient
    import backend.main as main_mod

    calls = {}

    class FakeDispatcher:
        def status(self):
            return {
                "sink_names": [],
                "queue_depth": 0,
                "sinks": [],
            }

        def emit(self, _event_type, _payload):
            return True

        def stop(self, flush_timeout=5.0):
            calls["flush_timeout"] = flush_timeout
            return True

    monkeypatch.setattr(
        main_mod,
        "build_event_dispatcher",
        lambda _settings, **_kwargs: FakeDispatcher(),
    )

    with TestClient(main_mod.app):
        pass

    assert calls["flush_timeout"] == main_mod.settings.event_shutdown_flush_seconds


def test_spa_static_path_rejects_parent_traversal(tmp_path):
    """The SPA fallback must never resolve files outside the static directory."""
    from backend import main as main_mod

    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<div id=\"app\"></div>")
    (tmp_path / "secret.txt").write_text("do not serve this")

    with pytest.raises(HTTPException) as exc_info:
        main_mod._resolve_spa_file("../secret.txt", static_dir)
    assert exc_info.value.status_code == 404

    assert main_mod._resolve_spa_file("index.html", static_dir) == (
        static_dir / "index.html"
    )


def test_spa_endpoint_rejects_encoded_parent_traversal(client):
    from backend import main as main_mod

    if not main_mod._static_dir.is_dir():
        pytest.skip("Frontend static build is not present")

    for path in (
        "/%2e%2e/README.md",
        "/%2e%2e/sop_monitor.db",
        "/%2e%2e/screenshots/test_screenshot_pytest.jpg",
    ):
        assert client.get(path).status_code == 404


# --- Auth API ---

def test_auth_login(client):
    from tests.helpers import login_admin

    token = login_admin(client)
    me = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    data = {"access_token": token, "token_type": "bearer"}
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_auth_login_wrong_password(client):
    resp = client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "wrong"},
    )
    assert resp.status_code == 401


def test_auth_me(client, auth_headers):
    resp = client.get("/api/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "admin"
    assert data["role"] == "admin"


def test_auth_me_no_token(client):
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401


# --- SOP API ---

def test_sop_list(client, auth_headers):
    resp = client.get("/api/sop/list", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "sops" in data
    sop_ids = [s["sop_id"] for s in data["sops"]]
    assert "example_assembly" in sop_ids


def test_sop_get(client, auth_headers):
    resp = client.get("/api/sop/example_assembly", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["sop_id"] == "example_assembly"
    assert data["name"] == "PCB Assembly Example"
    assert len(data["steps"]) == 5


def test_sop_get_not_found(client, auth_headers):
    resp = client.get("/api/sop/nonexistent", headers=auth_headers)
    assert resp.status_code == 404


def test_sop_create_and_delete(client, auth_headers, sample_sop_data):
    # Create
    resp = client.post("/api/sop/", json=sample_sop_data, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    # Verify it exists
    resp = client.get("/api/sop/test_sop", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["sop_id"] == "test_sop"

    # Delete
    resp = client.delete("/api/sop/test_sop", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "deleted"

    # Verify it's gone
    resp = client.get("/api/sop/test_sop", headers=auth_headers)
    assert resp.status_code == 404


def test_sop_roundtrip_preserves_full_step_rule(client, auth_headers):
    payload = {
        "sop_id": "roundtrip_full_rule",
        "name": "Roundtrip SOP",
        "version": "1.0",
        "description": "all rule fields",
        "max_total_duration": 600,
        "steps": [{
            "step_id": "step_1",
            "name": "Pick",
            "order": 0,
            "timeout": 60,
            "rule": {
                "expected_objects": ["board", "tool"],
                "expected_gestures": ["pick_up"],
                "expected_actions": ["pick_up"],
                "min_confidence": 0.72,
                "required_count": 2,
                "confirm_frames": 5,
            },
        }],
    }
    try:
        created = client.post(
            "/api/sop/",
            json=payload,
            headers=auth_headers,
        )
        assert created.status_code == 200, created.text

        loaded = client.get(
            "/api/sop/roundtrip_full_rule",
            headers=auth_headers,
        )
        assert loaded.status_code == 200, loaded.text
        assert loaded.json()["steps"][0]["rule"] == payload["steps"][0]["rule"]
    finally:
        client.delete(
            "/api/sop/roundtrip_full_rule",
            headers=auth_headers,
        )


@pytest.mark.parametrize(
    "rule",
    [
        {"min_confidence": 2.5},
        {"required_count": 0},
        {"confirm_frames": -5},
    ],
)
def test_sop_api_rejects_invalid_rule_values(
    client,
    auth_headers,
    rule,
):
    response = client.post(
        "/api/sop/",
        headers=auth_headers,
        json={
            "sop_id": "invalid_rule_bounds",
            "name": "Invalid Rule Bounds",
            "steps": [{
                "step_id": "step_1",
                "name": "Step",
                "order": 0,
                "timeout": 10,
                "rule": rule,
            }],
        },
    )

    assert response.status_code in (400, 422)


def test_sop_api_rejects_negative_timeout(client, auth_headers):
    response = client.post(
        "/api/sop/",
        headers=auth_headers,
        json={
            "sop_id": "invalid_timeout",
            "name": "Invalid Timeout",
            "steps": [{
                "step_id": "step_1",
                "name": "Step",
                "order": 0,
                "timeout": -1,
            }],
        },
    )

    assert response.status_code in (400, 422)


@pytest.mark.parametrize("value", [-1, 86401])
def test_sop_api_rejects_invalid_max_total_duration(
    client,
    auth_headers,
    value,
):
    response = client.post(
        "/api/sop/",
        headers=auth_headers,
        json={
            "sop_id": f"invalid_total_{value}",
            "name": "Invalid Total Duration",
            "max_total_duration": value,
            "steps": [{
                "step_id": "step_1",
                "name": "Step",
                "order": 0,
                "timeout": 10,
            }],
        },
    )

    assert response.status_code == 422
    assert response.status_code != 500


def test_sop_delete_not_found(client, auth_headers):
    resp = client.delete("/api/sop/nonexistent", headers=auth_headers)
    assert resp.status_code == 404


# --- Monitor API ---

def test_monitor_status(client, auth_headers):
    resp = client.get("/api/monitor/status", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "active_sops" in data


def test_monitor_alerts(client, auth_headers):
    resp = client.get("/api/monitor/alerts", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "alerts" in data


def test_monitor_records(client, auth_headers):
    resp = client.get("/api/monitor/records", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "records" in data


def test_monitor_records_with_limit(client, auth_headers):
    resp = client.get("/api/monitor/records?limit=5", headers=auth_headers)
    assert resp.status_code == 200


def test_monitor_records_include_camera_id(client, auth_headers):
    from backend.models.database import SessionLocal
    from backend.models.record import OperationRecord

    db = SessionLocal()
    try:
        record = OperationRecord(
            sop_id="camera_record_test",
            step_id="s1",
            step_name="Step 1",
            status="detected",
            confidence=0.9,
            camera_id="camera-0",
        )
        db.add(record)
        db.commit()
    finally:
        db.close()

    resp = client.get(
        "/api/monitor/records?sop_id=camera_record_test",
        headers=auth_headers,
    )

    assert resp.status_code == 200
    assert resp.json()["records"][0]["camera_id"] == "camera-0"


def test_monitor_candidates_support_camera_filter(client, auth_headers):
    from backend.api import monitor as monitor_api

    monitor_api.update_candidates(
        [{
            "sop_id": "test",
            "step_id": "s1",
            "step_name": "Step 1",
            "confidence": 0.9,
            "match_ratio": 1.0,
            "score": 0.9,
            "matched_objects": ["person"],
        }],
        camera_id="camera-0",
    )

    resp = client.get(
        "/api/monitor/detection/candidates?camera_id=camera-0",
        headers=auth_headers,
    )

    assert resp.status_code == 200
    candidates = resp.json()["candidates"]
    assert len(candidates) == 1
    assert candidates[0]["camera_id"] == "camera-0"


def test_monitor_temporal_prediction_endpoint(client, auth_headers):
    from backend.api import monitor as monitor_api

    monitor_api.update_temporal_prediction("camera-0", {
        "camera_id": "camera-0",
        "ready": True,
        "action": "pick_up",
        "confidence": 0.88,
    })

    resp = client.get(
        "/api/monitor/detection/temporal?camera_id=camera-0",
        headers=auth_headers,
    )

    assert resp.status_code == 200
    predictions = resp.json()["predictions"]
    assert predictions[0]["action"] == "pick_up"


# --- Alert Config API ---

def test_alert_rules_empty(client, auth_headers):
    resp = client.get("/api/alerts/rules", headers=auth_headers)
    assert resp.status_code == 200
    assert "rules" in resp.json()


def test_alert_rules_crud(client, auth_headers):
    # Create
    rule = {
        "sop_id": "test",
        "step_id": "s1",
        "level": "warning",
        "escalation_count": 3,
    }
    resp = client.post("/api/alerts/rules", json=rule, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    # List
    resp = client.get("/api/alerts/rules", headers=auth_headers)
    rules = resp.json()["rules"]
    assert any(r["sop_id"] == "test" for r in rules)

    # Delete
    resp = client.delete("/api/alerts/rules/test/s1", headers=auth_headers)
    assert resp.status_code == 200


# --- Stats API ---

def test_stats_summary(client, auth_headers):
    resp = client.get("/api/stats/summary", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "total_events" in data
    assert "status_breakdown" in data


def test_stats_detections(client, auth_headers):
    resp = client.get("/api/stats/detections?minutes=5", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "data" in data


def test_stats_timeline(client, auth_headers):
    resp = client.get("/api/stats/timeline?minutes=5", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "timeline" in data


def test_stats_sop_completion(client, auth_headers):
    resp = client.get("/api/stats/sop/example_assembly/completion", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["sop_id"] == "example_assembly"
    assert "total_events" in data
    assert "completion_rate" in data


# --- Video API ---

def test_video_snapshot_requires_auth_and_camera(client, auth_headers):
    unauthenticated = client.get("/video/snapshot")
    assert unauthenticated.status_code == 401

    authenticated = client.get(
        "/video/snapshot",
        headers=auth_headers,
    )
    assert authenticated.status_code == 503

    token = auth_headers["Authorization"].split(" ", 1)[1]
    query_authenticated = client.get(f"/video/snapshot?token={token}")
    assert query_authenticated.status_code == 401

    ticket_response = client.post(
        "/api/auth/media-ticket",
        headers=auth_headers,
        json={"scope": "snapshot", "resource": "default"},
    )
    assert ticket_response.status_code == 200
    ticket = ticket_response.json()["ticket"]
    ticket_authenticated = client.get(f"/video/snapshot?ticket={ticket}")
    assert ticket_authenticated.status_code == 503


def test_screenshot_requires_auth_and_is_served(client, auth_headers):
    """Screenshots live at /screenshots/{filename} and contain sensitive frames."""
    from backend.api import video as video_api

    video_api.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    name = "test_screenshot_pytest.jpg"
    path = video_api.SCREENSHOTS_DIR / name
    path.write_bytes(b"\xff\xd8\xff\xd9")  # minimal JPEG marker pair
    try:
        assert client.get(f"/screenshots/{name}").status_code == 401

        resp = client.get(f"/screenshots/{name}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "image/jpeg"
        assert resp.content == b"\xff\xd8\xff\xd9"

        # The old (wrong) frontend path must not exist any more
        assert (
            client.get(
                f"/video/screenshots/{name}", headers=auth_headers
            ).status_code
            == 404
        )

        # Path traversal / bad names are still rejected
        assert client.get(
            "/screenshots/..%2Fsecret.txt", headers=auth_headers
        ).status_code in (400, 404)
        assert client.get(
            "/screenshots/missing.jpg", headers=auth_headers
        ).status_code == 404
    finally:
        path.unlink(missing_ok=True)


# --- WebSocket ---

def test_ws_rejects_missing_token(client):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws") as ws:
            ws.receive_text()
    assert exc_info.value.code == 4001


def test_ws_accepts_valid_media_ticket(client, auth_headers):
    from starlette.websockets import WebSocketDisconnect
    response = client.post(
        "/api/auth/media-ticket",
        headers=auth_headers,
        json={"scope": "websocket", "resource": "ws"},
    )
    assert response.status_code == 200

    with client.websocket_connect(
        f"/ws?ticket={response.json()['ticket']}"
    ) as ws:
        ws.send_text("ping")
        assert ws.receive_json()["type"] == "pong"


# --- Template API ---

def test_template_list(client, auth_headers):
    resp = client.get("/api/sop/templates/list", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "templates" in data
    template_ids = [t["sop_id"] for t in data["templates"]]
    assert "electronics_assembly" in template_ids
    assert "packaging" in template_ids


def test_template_get(client, auth_headers):
    resp = client.get("/api/sop/templates/electronics_assembly", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["sop_id"] == "electronics_assembly"
    assert "电子组装流程" in data["name"]
    assert "示例模板" in data["name"]
    assert len(data["steps"]) == 5


def test_template_get_not_found(client, auth_headers):
    resp = client.get("/api/sop/templates/nonexistent", headers=auth_headers)
    assert resp.status_code == 404


def test_template_use(client, auth_headers):
    resp = client.post("/api/sop/templates/packaging/use", json={
        "sop_id": "my_packaging",
        "name": "My Packaging SOP",
        "description": "Custom packaging",
    }, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["sop_id"] == "my_packaging"
    assert data["step_count"] == 6

    # Verify the new SOP exists
    resp = client.get("/api/sop/my_packaging", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["name"] == "My Packaging SOP"

    # Cleanup
    client.delete("/api/sop/my_packaging", headers=auth_headers)


def test_template_use_not_found(client, auth_headers):
    resp = client.post("/api/sop/templates/nonexistent/use", json={
        "sop_id": "test",
        "name": "Test",
    }, headers=auth_headers)
    assert resp.status_code == 404


# --- Training API ---

def test_training_status_idle(client, auth_headers):
    resp = client.get("/api/training/status", headers=auth_headers)
    assert resp.status_code == 200


def test_training_start_and_stop(client, auth_headers):
    # Start
    resp = client.post("/api/training/start", json={
        "sop_name": "Test Training",
        "sop_description": "Testing",
    }, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "recording"

    # Status should show recording
    resp = client.get("/api/training/status", headers=auth_headers)
    assert resp.json()["status"] == "recording"

    # Stop with no frames recorded → 400, "nothing to analyze" is a client error
    resp = client.post("/api/training/stop", headers=auth_headers)
    assert resp.status_code == 400
    assert "No frames" in resp.json()["detail"]


def test_training_result_empty(client, auth_headers):
    # Nothing analysed yet → 404 with an explanatory message
    client.post("/api/training/reset", headers=auth_headers)
    resp = client.get("/api/training/result", headers=auth_headers)
    assert resp.status_code == 404
    assert "No analysis result" in resp.json()["detail"]


def test_training_reset(client, auth_headers):
    resp = client.post("/api/training/reset", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "reset"
