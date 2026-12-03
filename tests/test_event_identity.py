"""Stable event identity across retries and replays."""

from backend.extractor.event import SopEvent
from backend.integrations.events import EventDispatcher, build_envelope


class RecordingSink:
    name = "recording"

    def __init__(self):
        self.events = []

    def emit(self, event_type, payload):
        self.events.append((event_type, dict(payload)))


def test_sop_event_has_unique_event_id():
    first = SopEvent("sop", "step", "Step", "detected")
    second = SopEvent("sop", "step", "Step", "detected")

    assert first.event_id
    assert first.event_id != second.event_id
    assert first.to_dict()["event_id"] == first.event_id


def test_dispatcher_adds_event_id_once_and_preserves_it():
    sink = RecordingSink()
    dispatcher = EventDispatcher([sink], max_attempts=1, retry_base_seconds=0)
    payload = {"sop_id": "sop"}

    dispatcher.emit("sop_event", payload)
    dispatcher.emit("sop_event", payload)
    assert dispatcher.flush(timeout=1)

    event_id = payload["event_id"]
    assert event_id
    assert [event[1]["event_id"] for event in sink.events] == [event_id, event_id]


def test_dispatcher_keeps_supplied_event_id():
    sink = RecordingSink()
    dispatcher = EventDispatcher([sink], max_attempts=1, retry_base_seconds=0)

    dispatcher.emit("sop_event", {"event_id": "fixed-id"})
    assert dispatcher.flush(timeout=1)

    assert sink.events[0][1]["event_id"] == "fixed-id"


def test_envelope_exposes_payload_event_id():
    envelope = build_envelope("sop_event", {"event_id": "abc123"})

    assert envelope["event_id"] == "abc123"
    assert envelope["payload"]["event_id"] == "abc123"
