"""Tests for the transport-agnostic OPC UA / Modbus bridge core."""

import json

from bridge.core import BridgeProcessor, MappingRule, STATUS_CODES, TagTarget
from bridge.notifier import HttpAckNotifier


class FakeClient:
    def __init__(self, ack_value=False):
        self.writes = []
        self.reads = []
        self.ack_value = ack_value

    def write(self, tag, value):
        self.writes.append((tag, value))

    def read(self, tag):
        self.reads.append(tag)
        return self.ack_value


class FailingClient:
    def write(self, tag, value):
        raise RuntimeError("tag write failed")

    def read(self, tag):
        return False


class RecordingNotifier:
    def __init__(self):
        self.acks = []

    def post_ack(self, event_id, sink, status, detail=None):
        self.acks.append((event_id, sink, status, detail))


def _payload(event_id="event-1", status="completed", sop_id="sop", step_id="step"):
    return {
        "event_id": event_id,
        "status": status,
        "sop_id": sop_id,
        "step_id": step_id,
    }


def _rule(statuses=("completed", "timeout")):
    return MappingRule(
        sop_id="sop",
        step_id="*",
        statuses=statuses,
        target=TagTarget("opcua", "ns=2;s=AI_SOP.STATUS", "ns=2;s=AI_SOP.ACK"),
    )


def test_status_codes_are_stable():
    assert STATUS_CODES["detected"] == 0
    assert STATUS_CODES["completed"] == 1
    assert STATUS_CODES["timeout"] == 2
    assert STATUS_CODES["error"] == 3
    assert STATUS_CODES["skipped"] == 4


def test_mapping_matches_sop_step_and_status():
    rule = _rule()

    assert rule.matches(_payload(status="completed"))
    assert rule.matches(_payload(step_id="other-step"))
    assert not rule.matches(_payload(status="detected"))
    assert rule.matches(_payload(sop_id="other")) is False

    wildcard = MappingRule(
        sop_id="*",
        step_id="*",
        statuses=None,
        target=TagTarget("modbus", 100, 101),
    )
    assert wildcard.matches(_payload(status="detected"))


def test_handle_event_writes_status_code_and_dedupes():
    client = FakeClient()
    notifier = RecordingNotifier()
    processor = BridgeProcessor(
        [_rule()],
        {"opcua": client},
        notifier,
        ack_timeout_seconds=10,
        clock=lambda: 100.0,
    )

    assert processor.handle_event(_payload()) is True
    assert client.writes == [("ns=2;s=AI_SOP.STATUS", 1)]
    assert processor.pending_count == 1

    # Duplicate delivery of the same event must not write the tag twice.
    assert processor.handle_event(_payload()) is False
    assert client.writes == [("ns=2;s=AI_SOP.STATUS", 1)]


def test_tick_posts_acked_and_clears_pending():
    client = FakeClient(ack_value=True)
    notifier = RecordingNotifier()
    processor = BridgeProcessor(
        [_rule()], {"opcua": client}, notifier,
        ack_timeout_seconds=10, clock=lambda: 100.0,
    )
    processor.handle_event(_payload())

    results = processor.tick()

    assert results[0]["status"] == "acked"
    assert notifier.acks[0][:3] == ("event-1", "opcua", "acked")
    assert client.reads == ["ns=2;s=AI_SOP.ACK"]
    assert processor.pending_count == 0
    assert processor.tick() == []


def test_tick_posts_timeout_after_deadline():
    now = {"value": 100.0}
    client = FakeClient(ack_value=False)
    notifier = RecordingNotifier()
    processor = BridgeProcessor(
        [_rule()], {"opcua": client}, notifier,
        ack_timeout_seconds=5, clock=lambda: now["value"],
    )
    processor.handle_event(_payload())

    assert processor.tick() == []
    now["value"] = 106.0
    results = processor.tick()

    assert results[0]["status"] == "timeout"
    assert notifier.acks[0][:3] == ("event-1", "opcua", "timeout")
    assert processor.pending_count == 0


def test_write_failure_reports_failed_and_leaves_no_pending_state():
    notifier = RecordingNotifier()
    processor = BridgeProcessor(
        [_rule()], {"opcua": FailingClient()}, notifier,
        ack_timeout_seconds=5, clock=lambda: 100.0,
    )

    assert processor.handle_event(_payload()) is False
    assert processor.pending_count == 1
    assert processor.tick() == [{
        "event_id": "event-1",
        "status": "failed",
        "sink": "opcua",
    }]
    assert processor.pending_count == 0
    assert notifier.acks[0][:3] == ("event-1", "opcua", "failed")


class FlakyNotifier(RecordingNotifier):
    def __init__(self):
        super().__init__()
        self.fail_next = True

    def post_ack(self, event_id, sink, status, detail=None):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("backend unavailable")
        super().post_ack(event_id, sink, status, detail)


def test_observed_ack_is_not_downgraded_to_timeout():
    now = {"value": 100.0}
    client = FakeClient(ack_value=True)
    notifier = FlakyNotifier()
    processor = BridgeProcessor(
        [_rule()], {"opcua": client}, notifier,
        ack_timeout_seconds=5, notify_retry_seconds=0,
        clock=lambda: now["value"],
    )
    processor.handle_event(_payload())

    # First tick observes the PLC ack but the backend post fails.
    assert processor.tick() == []
    # PLC resets its ack; without the resolved state this would become timeout.
    client.ack_value = False
    now["value"] = 200.0

    results = processor.tick()

    assert results[0]["status"] == "acked"
    assert [ack[2] for ack in notifier.acks] == ["acked"]


def test_edge_ack_mode_resets_sticky_ack_before_write():
    now = {"value": 100.0}

    class EdgeClient(FakeClient):
        def __init__(self):
            super().__init__(ack_value=False)

        def write(self, tag, value):
            super().write(tag, value)
            if tag == "ns=2;s=AI_SOP.ACK":
                self.ack_value = bool(value)

    client = EdgeClient()
    rule = MappingRule(
        sop_id="sop",
        step_id="*",
        statuses=("completed",),
        target=TagTarget(
            "opcua", "ns=2;s=AI_SOP.STATUS", "ns=2;s=AI_SOP.ACK",
            ack_mode="edge",
        ),
    )
    processor = BridgeProcessor(
        [rule], {"opcua": client}, RecordingNotifier(),
        ack_timeout_seconds=5, clock=lambda: now["value"],
    )

    processor.handle_event(_payload("event-a"))
    assert client.writes[:2] == [
        ("ns=2;s=AI_SOP.ACK", 0),
        ("ns=2;s=AI_SOP.STATUS", 1),
    ]
    assert processor.tick() == []

    client.ack_value = True
    assert processor.tick()[0]["status"] == "acked"

    # A sticky ack from event-a must not acknowledge event-b.
    processor.handle_event(_payload("event-b"))
    assert client.ack_value is False
    now["value"] = 112.0
    assert processor.tick()[0]["status"] == "timeout"


def test_required_transports_and_missing_endpoint_validation():
    from bridge.config import BridgeConfig
    from bridge.core import required_transports
    from bridge.main import build_processor

    rules = [_rule()]
    assert required_transports(rules) == {"opcua"}

    config = BridgeConfig(rules=rules, opcua_endpoint="")
    try:
        build_processor(config)
    except ValueError as exc:
        assert "opcua.endpoint" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")


def test_unmapped_event_is_ignored():
    client = FakeClient()
    processor = BridgeProcessor(
        [_rule(statuses=("timeout",))],
        {"opcua": client},
        RecordingNotifier(),
        clock=lambda: 100.0,
    )

    assert processor.handle_event(_payload(status="completed")) is False
    assert client.writes == []


def test_http_notifier_posts_payload_and_token():
    captured = {}

    class FakeResponse:
        def read(self):
            return b"{}"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def opener(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    notifier = HttpAckNotifier(
        "http://backend:8000",
        token="device-secret",
        opener=opener,
    )
    notifier.post_ack(
        "event-1", "opcua", "acked", {"tag": "ns=2;s=AI_SOP.STATUS"}
    )

    request = captured["request"]
    headers = {key.lower(): value for key, value in request.header_items()}
    body = json.loads(request.data)
    assert request.full_url == "http://backend:8000/api/integrations/acks"
    assert headers["x-ai-sop-ack-token"] == "device-secret"
    assert body == {
        "event_id": "event-1",
        "sink": "opcua",
        "status": "acked",
        "detail": {"tag": "ns=2;s=AI_SOP.STATUS"},
    }


def test_config_loads_mapping_rules(tmp_path):
    from bridge.config import load_config

    path = tmp_path / "bridge.yaml"
    path.write_text(
        """
ack_timeout_seconds: 7
mqtt:
  host: broker.local
  port: 1883
  topic: ai-sop/events
backend:
  url: http://backend:8000
  ack_token: device-secret
opcua:
  endpoint: opc.tcp://plc:4840
  write_node: ns=2;s=AI_SOP.STATUS
  ack_node: ns=2;s=AI_SOP.ACK
mappings:
  - sop_id: "*"
    step_id: "*"
    statuses: [completed, timeout]
    target: opcua
""",
        encoding="utf-8",
    )

    config = load_config(path)

    assert config.ack_timeout_seconds == 7
    assert config.mqtt_host == "broker.local"
    assert config.backend_url == "http://backend:8000"
    assert config.opcua_endpoint == "opc.tcp://plc:4840"
    assert len(config.rules) == 1
    rule = config.rules[0]
    assert rule.statuses == ("completed", "timeout")
    assert rule.target.kind == "opcua"
    assert rule.target.write == "ns=2;s=AI_SOP.STATUS"
    assert rule.target.ack == "ns=2;s=AI_SOP.ACK"
