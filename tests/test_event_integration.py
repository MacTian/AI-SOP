import hashlib
import hmac
import json
import threading
import time

from backend.integrations.events import (
    EventDispatcher,
    MQTTSink,
    WebhookSink,
    build_event_dispatcher,
)


class RecordingSink:
    name = "recording"

    def __init__(self):
        self.events = []

    def emit(self, event_type, payload):
        self.events.append((event_type, payload))


class FailingSink:
    name = "failing"

    def emit(self, _event_type, _payload):
        raise RuntimeError("sink unavailable")


def test_dispatcher_fans_out_and_isolates_failures():
    recording = RecordingSink()
    dispatcher = EventDispatcher(
        [recording, FailingSink()],
        max_attempts=1,
        retry_base_seconds=0,
    )

    dispatcher.emit("sop_event", {"sop_id": "test"})
    assert dispatcher.flush(timeout=1)

    assert recording.events[0][0] == "sop_event"
    assert recording.events[0][1]["sop_id"] == "test"
    status = dispatcher.status()
    assert status["sinks"][0]["delivered"] == 1
    assert status["sinks"][1]["dead_lettered"] == 1


def test_emit_does_not_block_on_slow_sink():
    started = threading.Event()
    release = threading.Event()

    class SlowSink:
        name = "slow"

        def emit(self, _event_type, _payload):
            started.set()
            release.wait(timeout=1)

    dispatcher = EventDispatcher(
        [SlowSink()],
        max_attempts=1,
        retry_base_seconds=0,
    )

    begin = time.monotonic()
    dispatcher.emit("sop_event", {"sop_id": "test"})
    elapsed = time.monotonic() - begin

    assert elapsed < 0.1
    assert started.wait(timeout=1)
    release.set()
    assert dispatcher.flush(timeout=1)


def test_worker_retries_until_success():
    class FlakySink:
        name = "flaky"

        def __init__(self):
            self.attempts = 0

        def emit(self, _event_type, _payload):
            self.attempts += 1
            if self.attempts < 3:
                raise RuntimeError("temporary failure")

    sink = FlakySink()
    dispatcher = EventDispatcher(
        [sink],
        max_attempts=3,
        retry_base_seconds=0,
    )

    dispatcher.emit("sop_event", {"sop_id": "test"})
    assert dispatcher.flush(timeout=1)

    status = dispatcher.status()["sinks"][0]
    assert sink.attempts == 3
    assert status["delivered"] == 1
    assert status["failed_attempts"] == 2
    assert status["dead_lettered"] == 0


def test_full_queue_drops_instead_of_blocking():
    started = threading.Event()
    release = threading.Event()

    class BlockingSink:
        name = "blocking"

        def emit(self, _event_type, _payload):
            started.set()
            release.wait(timeout=1)

    dispatcher = EventDispatcher(
        [BlockingSink()],
        queue_size=1,
        max_attempts=1,
        retry_base_seconds=0,
    )
    assert dispatcher.emit("sop_event", {"sequence": 1})
    assert started.wait(timeout=1)
    assert dispatcher.emit("sop_event", {"sequence": 2})
    assert dispatcher.emit("sop_event", {"sequence": 3}) is False

    release.set()
    assert dispatcher.flush(timeout=1)
    assert dispatcher.status()["sinks"][0]["dropped"] == 1


def test_dead_letter_store_failure_does_not_kill_sink_worker():
    class BrokenStore:
        def append(self, **_kwargs):
            raise OSError("disk full")

    class FailingThenRecordingSink:
        name = "failing"

        def __init__(self):
            self.calls = 0

        def emit(self, _event_type, _payload):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary")

    sink = FailingThenRecordingSink()
    dispatcher = EventDispatcher(
        [sink],
        max_attempts=1,
        retry_base_seconds=0,
        dead_letter_store=BrokenStore(),
    )

    assert dispatcher.emit("sop_event", {"n": 1})
    time.sleep(0.1)
    assert dispatcher.emit("sop_event", {"n": 2})
    assert dispatcher.flush(timeout=1)

    status = dispatcher.status()["sinks"][0]
    assert sink.calls == 2
    assert status["active"] == 0
    assert status["dead_letter_store_failures"] == 1


def test_webhook_sink_signs_request_body():
    captured = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    def opener(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    sink = WebhookSink(
        "https://example.com/events",
        "shared-secret",
        opener=opener,
    )
    sink.emit("sop_event", {"sop_id": "test"})

    request = captured["request"]
    expected = hmac.new(
        b"shared-secret",
        request.data,
        hashlib.sha256,
    ).hexdigest()
    assert request.full_url == "https://example.com/events"
    assert request.get_header("X-ai-sop-event") == "sop_event"
    assert request.get_header("X-ai-sop-signature") == f"sha256={expected}"
    assert json.loads(request.data)["payload"]["sop_id"] == "test"


def test_mqtt_sink_publishes_complete_envelope():
    calls = []

    def fake_publish(topic, payload, **kwargs):
        calls.append((topic, payload, kwargs))

    sink = MQTTSink(
        topic="ai-sop/events",
        hostname="mqtt.local",
        port=1884,
        username="user",
        password="pass",
        publish_func=fake_publish,
    )
    sink.emit("alert", {"message": "timeout"})

    topic, payload, kwargs = calls[0]
    envelope = json.loads(payload)
    assert topic == "ai-sop/events"
    assert envelope["event_type"] == "alert"
    assert envelope["payload"]["message"] == "timeout"
    assert kwargs["hostname"] == "mqtt.local"
    assert kwargs["port"] == 1884
    assert kwargs["auth"]["username"] == "user"


def test_build_event_dispatcher_uses_configured_sinks():
    class Config:
        webhook_url = "https://example.com/events"
        webhook_secret = "secret"
        mqtt_broker = "mqtt.local"
        mqtt_port = 1883
        mqtt_topic = "ai-sop/events"
        mqtt_username = ""
        mqtt_password = ""
        event_queue_size = 10
        event_max_attempts = 2
        event_retry_base_seconds = 0
        event_shutdown_flush_seconds = 1

    dispatcher = build_event_dispatcher(Config())

    assert dispatcher.status()["sink_names"] == ["webhook", "mqtt"]
