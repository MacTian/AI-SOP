"""Bridge acknowledgement persistence across restarts."""

from __future__ import annotations

from bridge.core import BridgeProcessor, MappingRule, TagTarget


class FakePlc:
    def __init__(self):
        self.values = {}
        self.writes = []
        self.ack_value = 0

    def write(self, tag, value):
        self.values[tag] = value
        self.writes.append((tag, value))

    def read(self, tag):
        return self.ack_value


class RecordingNotifier:
    def __init__(self, failures=0):
        self.failures = failures
        self.acks = []

    def post_ack(self, event_id, sink, status, detail):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("backend unavailable")
        self.acks.append((event_id, sink, status))


def _processor(state_path, plc, notifier, clock):
    from bridge.state import BridgeStateStore

    rule = MappingRule(
        sop_id="sop",
        step_id="step",
        statuses=("completed",),
        target=TagTarget(
            "opcua",
            "write",
            "ack",
            ack_mode="level",
        ),
    )
    return BridgeProcessor(
        [rule],
        {"opcua": plc},
        notifier,
        ack_timeout_seconds=5,
        clock=clock,
        state_store=BridgeStateStore(state_path),
    )


def test_pending_write_survives_restart_and_acks_once(tmp_path):
    now = [100.0]
    plc = FakePlc()
    notifier = RecordingNotifier()
    state_path = tmp_path / "bridge-state.db"
    event = {
        "event_id": "event-1",
        "sop_id": "sop",
        "step_id": "step",
        "status": "completed",
    }

    first = _processor(state_path, plc, notifier, lambda: now[0])
    assert first.handle_event(event) is True
    assert plc.writes == [("write", 1)]

    restarted = _processor(state_path, plc, notifier, lambda: now[0])
    assert restarted.handle_event(event) is False
    assert plc.writes == [("write", 1)]

    plc.ack_value = 1
    assert restarted.tick() == [{
        "event_id": "event-1",
        "status": "acked",
        "sink": "opcua",
    }]
    assert notifier.acks == [("event-1", "opcua", "acked")]
    assert restarted.tick() == []


def test_completed_event_is_not_rewritten_after_restart(tmp_path):
    now = [100.0]
    plc = FakePlc()
    notifier = RecordingNotifier()
    state_path = tmp_path / "bridge-state.db"
    event = {
        "event_id": "event-2",
        "sop_id": "sop",
        "step_id": "step",
        "status": "completed",
    }
    processor = _processor(state_path, plc, notifier, lambda: now[0])
    processor.handle_event(event)
    plc.ack_value = 1
    processor.tick()

    restarted = _processor(state_path, plc, notifier, lambda: now[0])
    assert restarted.handle_event(event) is False
    assert plc.writes == [("write", 1)]


def test_notification_retry_state_survives_restart(tmp_path):
    now = [100.0]
    plc = FakePlc()
    failing = RecordingNotifier(failures=1)
    state_path = tmp_path / "bridge-state.db"
    event = {
        "event_id": "event-3",
        "sop_id": "sop",
        "step_id": "step",
        "status": "completed",
    }
    processor = _processor(state_path, plc, failing, lambda: now[0])
    processor.handle_event(event)
    plc.ack_value = 1
    assert processor.tick() == []

    succeeding = RecordingNotifier()
    restarted = _processor(state_path, plc, succeeding, lambda: now[0] + 2)
    assert restarted.tick() == [{
        "event_id": "event-3",
        "status": "acked",
        "sink": "opcua",
    }]
    assert succeeding.acks == [("event-3", "opcua", "acked")]


def test_bridge_config_has_stable_mqtt_session_defaults(tmp_path):
    from bridge.config import load_config

    path = tmp_path / "bridge.yaml"
    path.write_text(
        """
mqtt:
  host: broker
  topic: ai-sop/events
mappings:
  - target: opcua
    sop_id: "*"
    step_id: "*"
    write: write
    ack: ack
""",
        encoding="utf-8",
    )
    config = load_config(path)

    assert config.mqtt_client_id == "ai-sop-bridge"
    assert config.mqtt_clean_session is False
    assert config.state_path.endswith("bridge-state.db")


def test_write_failure_notification_retries_after_restart(tmp_path):
    now = [100.0]
    plc = FakePlc()
    failing_notifier = RecordingNotifier(failures=1)
    state_path = tmp_path / "bridge-state.db"
    event = {
        "event_id": "write-failed-1",
        "sop_id": "sop",
        "step_id": "step",
        "status": "completed",
    }

    # Force all PLC write attempts to fail.
    class FailingPlc(FakePlc):
        def write(self, tag, value):
            raise RuntimeError("PLC unavailable")

    failed_plc = FailingPlc()
    processor = _processor(
        state_path,
        failed_plc,
        failing_notifier,
        lambda: now[0],
    )
    assert processor.handle_event(event) is False
    assert processor.pending_count == 1
    assert failed_plc.writes == []
    assert failing_notifier.acks == []

    # The notification is retried after restart without writing the PLC.
    succeeding_notifier = RecordingNotifier()
    restarted = _processor(
        state_path,
        plc,
        succeeding_notifier,
        lambda: now[0] + 2,
    )
    results = restarted.tick()

    assert results == [{
        "event_id": "write-failed-1",
        "status": "failed",
        "sink": "opcua",
    }]
    assert succeeding_notifier.acks == [
        ("write-failed-1", "opcua", "failed")
    ]
    assert plc.writes == []

    # A later duplicate cannot create another pending failed outcome.
    assert restarted.handle_event(event) is False
    assert restarted.tick() == []
    assert succeeding_notifier.acks == [
        ("write-failed-1", "opcua", "failed")
    ]


def test_duplicate_write_failure_does_not_duplicate_pending(tmp_path):
    now = [100.0]
    plc = FakePlc()
    notifier = RecordingNotifier(failures=10)
    state_path = tmp_path / "bridge-state.db"
    event = {
        "event_id": "write-failed-2",
        "sop_id": "sop",
        "step_id": "step",
        "status": "completed",
    }

    class FailingPlc(FakePlc):
        def write(self, tag, value):
            raise RuntimeError("PLC unavailable")

    processor = _processor(
        state_path,
        FailingPlc(),
        notifier,
        lambda: now[0],
    )
    assert processor.handle_event(event) is False
    assert processor.handle_event(event) is False
    assert processor.pending_count == 1
