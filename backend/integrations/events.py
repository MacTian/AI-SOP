"""External event sinks for SOP state changes and alerts."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import threading
from datetime import datetime, timezone
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


class EventDispatcher:
    """Fan out events while isolating failures from the monitor loop."""

    def __init__(self, sinks: list):
        self._sinks = sinks
        self._lock = threading.Lock()
        self._delivery_count = 0
        self._failure_count = 0
        self._last_error: str | None = None

    def emit(self, event_type: str, payload: dict) -> None:
        for sink in self._sinks:
            try:
                sink.emit(event_type, payload)
                with self._lock:
                    self._delivery_count += 1
            except Exception as exc:
                with self._lock:
                    self._failure_count += 1
                    self._last_error = f"{getattr(sink, 'name', 'sink')}: {exc}"
                logger.warning(f"Event sink failed: {self._last_error}")

    def status(self) -> dict:
        with self._lock:
            return {
                "sink_names": [
                    getattr(sink, "name", sink.__class__.__name__)
                    for sink in self._sinks
                ],
                "delivery_count": self._delivery_count,
                "failure_count": self._failure_count,
                "last_error": self._last_error,
            }


class WebhookSink:
    """POST an HMAC-signed JSON event envelope."""

    name = "webhook"

    def __init__(
        self,
        url: str,
        secret: str,
        timeout: float = 5.0,
        opener=urlopen,
    ):
        self.url = url
        self.secret = secret.encode("utf-8")
        self.timeout = timeout
        self._opener = opener

    def emit(self, event_type: str, payload: dict) -> None:
        envelope = build_envelope(event_type, payload)
        body = json.dumps(
            envelope,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        signature = hmac.new(self.secret, body, hashlib.sha256).hexdigest()
        request = Request(
            self.url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-AI-SOP-Event": event_type,
                "X-AI-SOP-Signature": f"sha256={signature}",
            },
        )
        with self._opener(request, timeout=self.timeout) as response:
            status = getattr(response, "status", 200)
            if status >= 400:
                raise RuntimeError(f"Webhook returned HTTP {status}")


class MQTTSink:
    """Publish event envelopes to MQTT."""

    name = "mqtt"

    def __init__(
        self,
        topic: str,
        hostname: str,
        port: int = 1883,
        username: str | None = None,
        password: str | None = None,
        publish_func=None,
    ):
        self.topic = topic
        self.hostname = hostname
        self.port = port
        self.username = username
        self.password = password
        self._publish = publish_func

    def emit(self, event_type: str, payload: dict) -> None:
        if self._publish is None:
            from paho.mqtt import publish as mqtt_publish
            self._publish = mqtt_publish.single
        envelope = build_envelope(event_type, payload)
        kwargs = {
            "hostname": self.hostname,
            "port": self.port,
            "qos": 1,
        }
        if self.username:
            kwargs["auth"] = {
                "username": self.username,
                "password": self.password or "",
            }
        self._publish(
            self.topic,
            json.dumps(envelope, ensure_ascii=False),
            **kwargs,
        )


def build_envelope(event_type: str, payload: dict) -> dict:
    return {
        "event_type": event_type,
        "source": "ai-sop-monitor",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }


def build_event_dispatcher(config) -> EventDispatcher:
    """Build sinks from application settings."""
    sinks = []
    if config.webhook_url:
        sinks.append(
            WebhookSink(
                config.webhook_url,
                config.webhook_secret,
            )
        )
    if config.mqtt_broker:
        sinks.append(
            MQTTSink(
                topic=config.mqtt_topic,
                hostname=config.mqtt_broker,
                port=config.mqtt_port,
                username=config.mqtt_username or None,
                password=config.mqtt_password or None,
            )
        )
    return EventDispatcher(sinks)
