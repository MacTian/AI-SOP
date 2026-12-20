"""Persistent outbox worker for external integration deliveries."""

from __future__ import annotations

import logging
import threading
import time

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.outbox import OutboxEvent


logger = logging.getLogger(__name__)
_store_failure_lock = threading.Lock()
_store_failures = 0
_last_store_error: str | None = None


def record_outbox_store_failure(error: str) -> None:
    global _store_failures, _last_store_error
    with _store_failure_lock:
        _store_failures += 1
        _last_store_error = error


def enqueue_outbox(
    db: Session,
    *,
    event_id: str,
    event_type: str,
    payload: dict,
) -> OutboxEvent:
    existing = (
        db.query(OutboxEvent)
        .filter(
            OutboxEvent.event_id == event_id,
            OutboxEvent.event_type == event_type,
        )
        .first()
    )
    if existing is not None:
        return existing
    now = time.time()
    row = OutboxEvent(
        event_id=event_id,
        event_type=event_type,
        payload=payload,
        status="pending",
        attempt_count=0,
        next_attempt_epoch=now,
        created_at_epoch=now,
    )
    db.add(row)
    db.flush()
    return row


class OutboxWorker:
    """Poll durable outbox rows and deliver them with persisted retry state."""

    def __init__(
        self,
        dispatcher,
        session_factory,
        *,
        max_attempts: int = 3,
        retry_base_seconds: float = 1.0,
        retry_max_seconds: float = 30.0,
        poll_interval: float = 0.2,
        dead_letter_store=None,
    ):
        self.dispatcher = dispatcher
        self.session_factory = session_factory
        self.max_attempts = max(int(max_attempts), 1)
        self.retry_base_seconds = max(float(retry_base_seconds), 0.0)
        self.retry_max_seconds = max(float(retry_max_seconds), 0.0)
        self.poll_interval = max(float(poll_interval), 0.01)
        self.dead_letter_store = dead_letter_store
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._dead_letter_store_failures = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="integration-outbox",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> bool:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=max(float(timeout), 0.0))
        stopped = self._thread is None or not self._thread.is_alive()
        if stopped:
            self._thread = None
        return stopped

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.tick_once()
            except Exception:
                logger.exception("Outbox worker tick failed")
            self._stop_event.wait(self.poll_interval)

    def tick_once(self, limit: int = 100) -> int:
        now = time.time()
        db = self.session_factory()
        try:
            rows = (
                db.query(OutboxEvent)
                .filter(
                    OutboxEvent.status == "pending",
                    OutboxEvent.next_attempt_epoch <= now,
                )
                .order_by(OutboxEvent.id.asc())
                .limit(limit)
                .all()
            )
            for row in rows:
                self._deliver_row(db, row)
            return len(rows)
        finally:
            db.close()

    def _deliver_row(self, db: Session, row: OutboxEvent) -> None:
        payload = dict(row.payload or {})
        payload["event_id"] = row.event_id
        if not getattr(self.dispatcher, "configured", True):
            row.status = "unconfigured"
            row.last_error = "no external sinks configured"
            db.commit()
            return
        delivered, errors = self.dispatcher.deliver_once(
            row.event_type,
            payload,
        )
        now = time.time()
        if delivered:
            row.status = "delivered"
            row.delivered_at_epoch = now
            row.last_error = None
            db.commit()
            return

        row.attempt_count = int(row.attempt_count or 0) + 1
        row.last_error = "; ".join(errors)[:4000]
        if row.attempt_count >= self.max_attempts:
            row.status = "dead"
            db.commit()
            self._persist_dead_letter(row)
            return

        delay = min(
            self.retry_base_seconds * (2 ** (row.attempt_count - 1)),
            self.retry_max_seconds,
        )
        row.next_attempt_epoch = now + delay
        db.commit()

    def _persist_dead_letter(self, row: OutboxEvent) -> None:
        if self.dead_letter_store is None:
            return
        try:
            payload = dict(row.payload or {})
            payload["event_id"] = row.event_id
            self.dead_letter_store.append(
                sink_name="outbox",
                event_type=row.event_type,
                payload=payload,
                error=row.last_error or "delivery failed",
            )
        except Exception as exc:
            self._dead_letter_store_failures += 1
            logger.error("Outbox dead-letter append failed: %s", exc)

    def status(self) -> dict:
        now = time.time()
        db = self.session_factory()
        try:
            pending = (
                db.query(func.count(OutboxEvent.id))
                .filter(OutboxEvent.status == "pending")
                .scalar()
                or 0
            )
            dead = (
                db.query(func.count(OutboxEvent.id))
                .filter(OutboxEvent.status == "dead")
                .scalar()
                or 0
            )
            unconfigured = (
                db.query(func.count(OutboxEvent.id))
                .filter(OutboxEvent.status == "unconfigured")
                .scalar()
                or 0
            )
            oldest = (
                db.query(func.min(OutboxEvent.created_at_epoch))
                .filter(OutboxEvent.status == "pending")
                .scalar()
            )
        finally:
            db.close()
        with _store_failure_lock:
            store_failures = _store_failures
            last_store_error = _last_store_error
        return {
            "configured": bool(getattr(self.dispatcher, "configured", True)),
            "status": (
                "ok"
                if getattr(self.dispatcher, "configured", True)
                else "unconfigured"
            ),
            "pending": pending,
            "dead": dead,
            "unconfigured": unconfigured,
            "oldest_pending_age_seconds": (
                round(max(now - oldest, 0.0), 3)
                if oldest is not None
                else 0.0
            ),
            "store_failures": store_failures,
            "last_store_error": last_store_error,
            "dead_letter_store_failures": (
                self._dead_letter_store_failures
            ),
            "running": bool(
                self._thread is not None and self._thread.is_alive()
            ),
        }
