"""Zero-sink visibility, Compose wiring, and bridge environment contracts."""

from __future__ import annotations

from pathlib import Path
import uuid

import yaml

from backend.config import settings


ROOT = Path(__file__).resolve().parent.parent


def test_dispatcher_without_sinks_reports_unconfigured():
    from backend.integrations.events import EventDispatcher

    dispatcher = EventDispatcher([])

    assert dispatcher.configured is False
    delivered, errors = dispatcher.deliver_once(
        "sop_event",
        {"status": "completed"},
    )
    assert delivered is False
    assert any("no external sinks" in error.lower() for error in errors)
    assert dispatcher.emit("sop_event", {"status": "completed"}) is False
    status = dispatcher.status()
    assert status["configured"] is False
    assert status["status"] == "unconfigured"


def test_outbox_zero_sinks_marks_unconfigured_instead_of_delivered():
    from backend.integrations.events import EventDispatcher
    from backend.integrations.outbox import OutboxWorker, enqueue_outbox
    from backend.models.database import SessionLocal, init_db
    from backend.models.outbox import OutboxEvent

    init_db()
    event_id = f"unconfigured-{uuid.uuid4().hex}"
    db = SessionLocal()
    try:
        row = enqueue_outbox(
            db,
            event_id=event_id,
            event_type="sop_event",
            payload={"event_id": event_id, "status": "completed"},
        )
        db.commit()
        row_id = row.id
    finally:
        db.close()

    worker = OutboxWorker(
        EventDispatcher([]),
        SessionLocal,
        max_attempts=3,
        retry_base_seconds=0,
        poll_interval=0.01,
    )
    before = worker.status()
    worker.tick_once()

    db = SessionLocal()
    try:
        row = db.get(OutboxEvent, row_id)
        assert row.status == "unconfigured"
        assert row.delivered_at_epoch is None
        assert row.attempt_count == 0
        assert "no external sinks" in row.last_error.lower()
    finally:
        db.close()

    status = worker.status()
    assert status["configured"] is False
    assert status["unconfigured"] >= 1
    assert status["dead"] == before["dead"]
    worker.tick_once()
    db = SessionLocal()
    try:
        assert db.get(OutboxEvent, row_id).status == "unconfigured"
    finally:
        db.close()


def test_production_compose_passes_env_and_persists_all_runtime_state():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )
    service = compose["services"]["sop-monitor"]
    env_file = service.get("env_file")
    if isinstance(env_file, str):
        env_names = [env_file]
    else:
        env_names = [
            item["path"] if isinstance(item, dict) else item
            for item in (env_file or [])
        ]
    assert ".env" in env_names

    volumes = service["volumes"]
    assert "sop-runtime:/app/runtime" in volumes
    assert "sop-datasets:/app/datasets" in volumes
    assert "sop-trained-models:/app/trained_models" in volumes
    environment = service["environment"]
    assert environment["SOP_BINDINGS_PATH"] == "/app/runtime/sop_bindings.yaml"
    assert environment["SOP_DEAD_LETTER_PATH"] == "/app/runtime/dead_letters.jsonl"
    assert environment["SOP_MODELS_DIR"] == "/app/trained_models"
    assert environment["SOP_MQTT_BROKER"] == "${SOP_MQTT_BROKER:-sop-broker}"
    assert "SOP_INTEGRATION_ACK_TOKEN" in environment
    for volume in ("sop-runtime", "sop-datasets", "sop-trained-models"):
        assert volume in compose["volumes"]


def test_bridge_profile_wires_internal_services():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )
    services = compose["services"]
    assert "sop-broker" in services
    # The bundled broker is always available for the default monitor sink.
    assert not services["sop-broker"].get("profiles")
    bridge = services["sop-bridge"]
    env = bridge["environment"]
    if isinstance(env, dict):
        assert env["BRIDGE_BACKEND_URL"] == (
            "${BRIDGE_BACKEND_URL:-http://sop-monitor:8000}"
        )
        assert env["BRIDGE_MQTT_HOST"] == "${SOP_MQTT_BROKER:-sop-broker}"
    else:
        assert "BRIDGE_BACKEND_URL=http://sop-monitor:8000" in env
        assert "BRIDGE_MQTT_HOST=${SOP_MQTT_BROKER:-sop-broker}" in env
    assert "sop-broker" in bridge["depends_on"]
    assert any(
        "sop-bridge" in str(service.get("depends_on", ""))
        for name, service in services.items()
        if name != "sop-bridge"
    ) is False
    # The monitor talks to the broker, not to a host-local bridge.
    assert services["sop-monitor"]["environment"]["SOP_MQTT_BROKER"] == (
        "${SOP_MQTT_BROKER:-sop-broker}"
    )


def test_bridge_config_supports_container_environment_overrides(
    tmp_path,
    monkeypatch,
):
    from bridge.config import load_config

    path = tmp_path / "config.yaml"
    path.write_text(
        "\n".join([
            "mqtt:",
            "  host: localhost",
            "  port: 1883",
            "  topic: ai-sop/events",
            "backend:",
            "  url: http://localhost:8000",
            "mappings: []",
        ]),
        encoding="utf-8",
    )
    monkeypatch.setenv("BRIDGE_MQTT_HOST", "sop-broker")
    monkeypatch.setenv("BRIDGE_MQTT_PORT", "1884")
    monkeypatch.setenv("BRIDGE_BACKEND_URL", "http://sop-monitor:8000")

    config = load_config(path)

    assert config.mqtt_host == "sop-broker"
    assert config.mqtt_port == 1884
    assert config.backend_url == "http://sop-monitor:8000"


def test_bridge_filters_non_sop_envelopes_and_builds_paho_v2_client():
    from bridge.config import BridgeConfig
    from bridge.main import create_mqtt_client, is_sop_event_envelope

    event = {
        "event_type": "sop_event",
        "payload": {"status": "completed", "event_id": "e1"},
    }
    alert = {
        "event_type": "alert",
        "payload": {"level": "warning", "alert_id": "alert-1"},
    }
    assert is_sop_event_envelope(event) is True
    assert is_sop_event_envelope(alert) is False
    assert is_sop_event_envelope({"event_type": "sop_event", "payload": []}) is False

    client = create_mqtt_client(BridgeConfig())
    assert client is not None
