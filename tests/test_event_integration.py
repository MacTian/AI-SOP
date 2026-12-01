import hashlib
import hmac
import json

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
    dispatcher = EventDispatcher([recording, FailingSink()])

    dispatcher.emit("sop_event", {"sop_id": "test"})

    assert recording.events[0][0] == "sop_event"
    assert recording.events[0][1]["sop_id"] == "test"
    status = dispatcher.status()
    assert status["delivery_count"] == 1
    assert status["failure_count"] == 1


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

    dispatcher = build_event_dispatcher(Config())

    assert dispatcher.status()["sink_names"] == ["webhook", "mqtt"]
