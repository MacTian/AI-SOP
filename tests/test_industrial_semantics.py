"""ACK per-sink state, outbox dead-letter replay, and MQTT publish receipts."""

from __future__ import annotations

from uuid import uuid4


def _ack_payload(event_id, sink, status, detail=None):
    return {
        "event_id": event_id,
        "sink": sink,
        "status": status,
        "detail": detail or {},
    }


def test_ack_rows_are_isolated_per_sink_and_queryable(client, auth_headers):
    event_id = f"evt-{uuid4().hex}"
    for sink, status in (("opcua", "acked"), ("modbus", "pending")):
        response = client.post(
            "/api/integrations/acks",
            json=_ack_payload(event_id, sink, status),
            headers=auth_headers,
        )
        assert response.status_code == 200, response.text
    listed = client.get(
        "/api/integrations/acks",
        params={"event_id": event_id},
        headers=auth_headers,
    ).json()["acks"]
    assert {(row["sink"], row["status"]) for row in listed} == {
        ("opcua", "acked"),
        ("modbus", "pending"),
    }
    only_modbus = client.get(
        "/api/integrations/acks",
        params={"event_id": event_id, "sink": "modbus"},
        headers=auth_headers,
    ).json()["acks"]
    assert [row["sink"] for row in only_modbus] == ["modbus"]


def test_ack_state_machine_allows_progress_and_rejects_terminal_regression(
    client,
    auth_headers,
):
    event_id = f"evt-{uuid4().hex}"
    pending = client.post(
        "/api/integrations/acks",
        json=_ack_payload(event_id, "opcua", "pending"),
        headers=auth_headers,
    )
    assert pending.status_code == 200
    timeout = client.post(
        "/api/integrations/acks",
        json=_ack_payload(event_id, "opcua", "timeout", {"why": "slow"}),
        headers=auth_headers,
    )
    assert timeout.status_code == 200
    assert timeout.json()["status"] == "timeout"
    assert timeout.json()["acked_at"] is None
    late = client.post(
        "/api/integrations/acks",
        json=_ack_payload(event_id, "opcua", "acked", {"by": "plc"}),
        headers=auth_headers,
    )
    assert late.status_code == 200
    assert late.json()["status"] == "acked"
    assert late.json()["acked_at"] is not None
    assert late.json()["detail"] == {"by": "plc"}
    regressed = client.post(
        "/api/integrations/acks",
        json=_ack_payload(event_id, "opcua", "failed"),
        headers=auth_headers,
    )
    assert regressed.status_code == 409
    unchanged = client.get(
        "/api/integrations/acks",
        params={"event_id": event_id, "sink": "opcua"},
        headers=auth_headers,
    ).json()["acks"]
    assert unchanged[0]["status"] == "acked"


def test_dispatcher_outbox_replay_reenqueues_with_stable_event_id():
    from backend.integrations.events import EventDispatcher

    class RecordingSink:
        name = "webhook"

        def __init__(self):
            self.events = []

        def emit(self, event_type, payload):
            self.events.append((event_type, payload))

    sink = RecordingSink()
    dispatcher = EventDispatcher([sink], queue_size=4)
    try:
        payload = {"event_id": "dead-event-1", "status": "timeout"}
        assert dispatcher.replay("outbox", "sop_event", payload) is True
        assert dispatcher.flush(timeout=2)
        assert sink.events[0][0] == "sop_event"
        assert sink.events[0][1]["event_id"] == "dead-event-1"
        assert EventDispatcher([]).replay("outbox", "sop_event", payload) is False
    finally:
        dispatcher.stop()


def test_mqtt_sink_checks_publish_return_code_and_confirmation():
    import pytest

    from backend.integrations.events import MQTTSink

    class FailedInfo:
        rc = 4

        def wait_for_publish(self, timeout=None):
            raise AssertionError("must not wait after nonzero rc")

    sink = MQTTSink(
        "ai-sop/events",
        "broker",
        publish_func=lambda *a, **k: FailedInfo(),
    )
    with pytest.raises(RuntimeError, match="MQTT publish failed"):
        sink.emit("sop_event", {"event_id": "e1"})

    waits = []

    class OkInfo:
        rc = 0

        def wait_for_publish(self, timeout=None):
            waits.append(timeout)

    sink_ok = MQTTSink(
        "ai-sop/events",
        "broker",
        publish_func=lambda *a, **k: OkInfo(),
    )
    sink_ok.emit("sop_event", {"event_id": "e2"})
    assert waits and waits[0] is not None
