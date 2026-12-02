from backend.integrations.dead_letter import DeadLetterStore
from backend.integrations.events import EventDispatcher


def test_dead_letter_store_roundtrip(tmp_path):
    store = DeadLetterStore(tmp_path / "dead_letters.jsonl")

    record = store.append(
        sink_name="webhook",
        event_type="sop_event",
        payload={"sop_id": "assembly"},
        error="timeout",
    )

    assert store.get(record.id) == record
    assert store.list_records() == [record]
    assert store.delete(record.id) is True
    assert store.list_records() == []


def test_failed_delivery_is_persisted_and_can_be_replayed(tmp_path):
    class FlakySink:
        name = "flaky"

        def __init__(self):
            self.calls = 0

        def emit(self, _event_type, _payload):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary failure")

    store = DeadLetterStore(tmp_path / "dead_letters.jsonl")
    sink = FlakySink()
    dispatcher = EventDispatcher(
        [sink],
        max_attempts=1,
        retry_base_seconds=0,
        dead_letter_store=store,
    )

    dispatcher.emit("sop_event", {"sop_id": "assembly"})
    assert dispatcher.flush(timeout=1)

    records = store.list_records()
    assert len(records) == 1
    assert records[0].sink_name == "flaky"

    assert dispatcher.replay(
        records[0].sink_name,
        records[0].event_type,
        records[0].payload,
    )
    assert dispatcher.flush(timeout=1)
    assert sink.calls == 2
    assert dispatcher.status()["delivery_count"] == 1


def test_dead_letter_api_requires_auth_and_supports_replay(
    client,
    auth_headers,
    tmp_path,
):
    from backend.api import integrations as integrations_api

    delivered = []

    class RecordingSink:
        name = "webhook"

        def emit(self, event_type, payload):
            delivered.append((event_type, payload))

    store = DeadLetterStore(tmp_path / "dead_letters.jsonl")
    record = store.append(
        sink_name="webhook",
        event_type="alert",
        payload={"message": "timeout"},
        error="failed",
    )
    dispatcher = EventDispatcher(
        [RecordingSink()],
        dead_letter_store=store,
    )
    integrations_api.set_dependencies(dispatcher, store)

    assert client.get("/api/integrations/dead-letters").status_code == 401

    listed = client.get(
        "/api/integrations/dead-letters",
        headers=auth_headers,
    )
    assert listed.status_code == 200
    assert listed.json()["dead_letters"][0]["id"] == record.id

    replayed = client.post(
        f"/api/integrations/dead-letters/{record.id}/replay",
        headers=auth_headers,
    )
    assert replayed.status_code == 200
    assert dispatcher.flush(timeout=1)
    assert delivered == [("alert", {"message": "timeout"})]

    deleted = client.delete(
        f"/api/integrations/dead-letters/{record.id}",
        headers=auth_headers,
    )
    assert deleted.status_code == 200
