"""Bridge heartbeat liveness, layered health, and delivery workflow gates."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _dispatcher(configured=True, sinks=("mqtt",)):
    return {
        "configured": configured,
        "sink_names": list(sinks) if configured else [],
        "failure_count": 0,
        "dropped": 0,
    }


def _outbox():
    return {
        "dead": 0,
        "store_failures": 0,
        "dead_letter_store_failures": 0,
    }


def test_integration_health_is_layered_and_requires_live_bridge_for_mqtt():
    from backend.integrations.health import build_integration_health

    unconfigured = build_integration_health(
        _dispatcher(False),
        _outbox(),
        bridge_required=False,
        bridge_last_seen_epoch=None,
        now=1000,
        heartbeat_timeout=30,
    )
    assert unconfigured["status"] == "unconfigured"
    assert unconfigured["sink_configured"] is False

    degraded = build_integration_health(
        _dispatcher(True),
        _outbox(),
        bridge_required=True,
        bridge_last_seen_epoch=900,
        now=1000,
        heartbeat_timeout=30,
    )
    assert degraded["status"] == "degraded"
    assert "bridge_consumer_offline" in degraded["degraded_reasons"]

    healthy = build_integration_health(
        _dispatcher(True),
        _outbox(),
        bridge_required=True,
        bridge_last_seen_epoch=990,
        now=1000,
        heartbeat_timeout=30,
        ack_counts={"acked": 3, "pending": 1},
    )
    assert healthy["status"] == "ok"
    assert healthy["sink_configured"] is True
    assert healthy["bridge_consumer_alive"] is True
    assert healthy["plc_ack_counts"] == {"acked": 3, "pending": 1}

    webhook_only = build_integration_health(
        _dispatcher(True, ("webhook",)),
        _outbox(),
        bridge_required=False,
        bridge_last_seen_epoch=None,
        now=1000,
        heartbeat_timeout=30,
    )
    assert webhook_only["status"] == "ok"


def test_bridge_heartbeat_api_tracks_consumer_and_health(
    client,
    auth_headers,
):
    heartbeat = client.post(
        "/api/integrations/bridge/heartbeat",
        headers=auth_headers,
        json={
            "consumer_id": "bridge-test",
            "role": "sop_event",
            "mqtt_topic": "ai-sop/events",
            "mappings": 2,
        },
    )
    assert heartbeat.status_code == 200, heartbeat.text
    assert heartbeat.json()["status"] == "ok"

    health = client.get("/health").json()
    assert health["integrations"]["bridge_consumer_alive"] is True
    assert "plc_ack_counts" in health["integrations"]
    assert health["integrations"]["bridge_last_seen_epoch"] is not None


def test_bridge_heartbeat_requires_auth(client):
    response = client.post(
        "/api/integrations/bridge/heartbeat",
        json={"consumer_id": "anonymous"},
    )
    assert response.status_code == 401


def test_bridge_heartbeat_sender_posts_token_and_payload():
    from bridge.config import BridgeConfig
    from bridge.main import send_bridge_heartbeat

    captured = {}

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_opener(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.method
        captured["token"] = request.headers.get("X-ai-sop-ack-token")
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return Response()

    sent = send_bridge_heartbeat(
        BridgeConfig(
            mqtt_client_id="bridge-1",
            mqtt_topic="ai-sop/events",
            backend_url="http://monitor:8000/",
            ack_token="secret-token",
            rules=[],
        ),
        opener=fake_opener,
    )
    assert sent is True
    assert captured["url"] == "http://monitor:8000/api/integrations/bridge/heartbeat"
    assert captured["method"] == "POST"
    assert captured["token"] == "secret-token"
    assert captured["body"]["consumer_id"] == "bridge-1"


def test_ci_runs_windows_backend_and_compose_config_validation():
    import yaml

    workflow = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    )
    jobs = workflow["jobs"]
    assert "windows" in jobs
    assert jobs["windows"]["runs-on"] == "windows-latest"
    assert any("pytest" in str(step.get("run", "")) for step in jobs["windows"]["steps"])
    assert "compose" in jobs
    assert any(
        "docker compose config" in str(step.get("run", ""))
        for step in jobs["compose"]["steps"]
    )
