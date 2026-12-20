"""External event sinks for SOP state changes and alerts."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import queue
import threading
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from uuid import uuid4

logger = logging.getLogger(__name__)


class _SinkWorker:
    """One bounded queue and delivery thread for a single sink."""

    def __init__(
        self,
        sink,
        queue_size: int,
        max_attempts: int,
        retry_base_seconds: float,
        retry_max_seconds: float,
        dead_letter_store=None,
    ):
        self.sink = sink
        self.name = getattr(sink, "name", sink.__class__.__name__)
        self._queue: queue.Queue = queue.Queue(maxsize=max(queue_size, 1))
        self._max_attempts = max(max_attempts, 1)
        self._retry_base_seconds = max(retry_base_seconds, 0.0)
        self._retry_max_seconds = max(retry_max_seconds, 0.0)
        self._dead_letter_store = dead_letter_store
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._stop_event = threading.Event()
        self._stopped = False
        self._active = 0
        self._delivered = 0
        self._failed_attempts = 0
        self._dead_lettered = 0
        self._dead_letter_store_failures = 0
        self._dropped = 0
        self._last_error: str | None = None
        self._last_dead_letter_id: str | None = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"event-sink-{self.name}",
            daemon=True,
        )
        self._thread.start()

    def enqueue(self, event_type: str, payload: dict) -> bool:
        with self._lock:
            if self._stopped:
                self._dropped += 1
                return False
            try:
                self._queue.put_nowait((event_type, payload))
                return True
            except queue.Full:
                self._dropped += 1
                return False

    def _run(self):
        while True:
            task = None
            with self._condition:
                while self._queue.empty() and not self._stopped:
                    self._condition.wait(timeout=0.1)
                if self._stopped and self._queue.empty():
                    return
                if not self._queue.empty():
                    task = self._queue.get_nowait()
                    self._active += 1

            if task is None:
                continue

            event_type, payload = task
            delivered = False
            for attempt in range(self._max_attempts):
                try:
                    self.sink.emit(event_type, payload)
                    delivered = True
                    break
                except Exception as exc:
                    with self._lock:
                        self._failed_attempts += 1
                        self._last_error = f"{self.name}: {exc}"
                    if attempt + 1 < self._max_attempts:
                        delay = min(
                            self._retry_base_seconds * (2 ** attempt),
                            self._retry_max_seconds,
                        )
                        if delay > 0:
                            self._stop_event.wait(delay)

            with self._condition:
                if delivered:
                    self._delivered += 1
                else:
                    self._dead_lettered += 1
                    logger.warning(f"Event sink dead-lettered: {self._last_error}")
                    if self._dead_letter_store is not None:
                        try:
                            record = self._dead_letter_store.append(
                                sink_name=self.name,
                                event_type=event_type,
                                payload=payload,
                                error=self._last_error or "delivery failed",
                            )
                            self._last_dead_letter_id = record.id
                        except Exception as exc:
                            self._dead_letter_store_failures += 1
                            self._last_error = (
                                f"{self.name} dead-letter store failed: {exc}"
                            )
                self._active -= 1
                self._condition.notify_all()

    def flush(self, timeout: float) -> bool:
        deadline = time.monotonic() + max(timeout, 0)
        with self._condition:
            while self._queue.empty() and self._active == 0:
                return True
            while time.monotonic() < deadline:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._condition.wait(timeout=min(remaining, 0.1))
                if self._queue.empty() and self._active == 0:
                    return True
        return False

    def stop(self, flush_timeout: float) -> bool:
        flushed = self.flush(flush_timeout)
        with self._condition:
            self._stopped = True
            self._stop_event.set()
            self._condition.notify_all()
        self._thread.join(timeout=1.0)
        return flushed

    def status(self) -> dict:
        with self._lock:
            return {
                "name": self.name,
                "queue_depth": self._queue.qsize(),
                "queue_capacity": self._queue.maxsize,
                "active": self._active,
                "delivered": self._delivered,
                "failed_attempts": self._failed_attempts,
                "dead_lettered": self._dead_lettered,
                "dead_letter_store_failures": (
                    self._dead_letter_store_failures
                ),
                "dropped": self._dropped,
                "last_error": self._last_error,
                "last_dead_letter_id": self._last_dead_letter_id,
                "running": self._thread.is_alive() and not self._stopped,
            }


class EventDispatcher:
    """Non-blocking fan-out with one isolated queue per sink."""

    def __init__(
        self,
        sinks: list,
        queue_size: int = 1000,
        max_attempts: int = 3,
        retry_base_seconds: float = 1.0,
        retry_max_seconds: float = 30.0,
        dead_letter_store=None,
    ):
        self._workers = [
            _SinkWorker(
                sink,
                queue_size=queue_size,
                max_attempts=max_attempts,
                retry_base_seconds=retry_base_seconds,
                retry_max_seconds=retry_max_seconds,
                dead_letter_store=dead_letter_store,
            )
            for sink in sinks
        ]

    @property
    def configured(self) -> bool:
        return bool(self._workers)

    def emit(self, event_type: str, payload: dict) -> bool:
        # Assign identity once at fan-out so retries, replays, and every sink
        # observe the same event_id.
        payload.setdefault("event_id", uuid4().hex)
        if not self._workers:
            return False
        results = [
            worker.enqueue(event_type, payload)
            for worker in self._workers
        ]
        return all(results)

    def flush(self, timeout: float = 5.0) -> bool:
        return all(worker.flush(timeout) for worker in self._workers)

    def stop(self, flush_timeout: float = 5.0) -> bool:
        return all(worker.stop(flush_timeout) for worker in self._workers)

    def replay(self, sink_name: str, event_type: str, payload: dict) -> bool:
        if sink_name == "outbox":
            if not self._workers:
                return False
            payload.setdefault("event_id", uuid4().hex)
            return all(
                worker.enqueue(event_type, payload)
                for worker in self._workers
            )
        for worker in self._workers:
            if worker.name == sink_name:
                return worker.enqueue(event_type, payload)
        return False

    def deliver_once(
        self,
        event_type: str,
        payload: dict,
    ) -> tuple[bool, list[str]]:
        """Synchronously attempt every configured sink once."""
        payload.setdefault("event_id", uuid4().hex)
        if not self._workers:
            return False, ["no external sinks configured"]
        errors = []
        for worker in self._workers:
            try:
                worker.sink.emit(event_type, payload)
            except Exception as exc:
                errors.append(f"{worker.name}: {exc}")
        return not errors, errors

    def status(self) -> dict:
        sinks = [worker.status() for worker in self._workers]
        return {
            "configured": self.configured,
            "status": "ok" if self.configured else "unconfigured",
            "sink_names": [sink["name"] for sink in sinks],
            "delivery_count": sum(sink["delivered"] for sink in sinks),
            "failure_count": sum(sink["dead_lettered"] for sink in sinks),
            "failed_attempts": sum(sink["failed_attempts"] for sink in sinks),
            "dropped": sum(sink["dropped"] for sink in sinks),
            "queue_depth": sum(sink["queue_depth"] for sink in sinks),
            "sinks": sinks,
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
        info = self._publish(
            self.topic,
            json.dumps(envelope, ensure_ascii=False),
            **kwargs,
        )
        if info is None:
            return
        rc = getattr(info, "rc", 0)
        if rc not in (0, None):
            raise RuntimeError(f"MQTT publish failed with rc={rc}")
        wait = getattr(info, "wait_for_publish", None)
        if callable(wait):
            wait(timeout=5.0)
        is_published = getattr(info, "is_published", None)
        if callable(is_published) and not is_published():
            raise RuntimeError("MQTT publish was not acknowledged")


def build_envelope(event_type: str, payload: dict) -> dict:
    return {
        "event_id": payload.get("event_id") or uuid4().hex,
        "event_type": event_type,
        "source": "ai-sop-monitor",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }


def build_event_dispatcher(config, dead_letter_store=None) -> EventDispatcher:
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
    return EventDispatcher(
        sinks,
        queue_size=getattr(config, "event_queue_size", 1000),
        max_attempts=getattr(config, "event_max_attempts", 3),
        retry_base_seconds=getattr(
            config,
            "event_retry_base_seconds",
            1.0,
        ),
        retry_max_seconds=getattr(
            config,
            "event_retry_max_seconds",
            30.0,
        ),
        dead_letter_store=dead_letter_store,
    )
