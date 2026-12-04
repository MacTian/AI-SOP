"""Durable outbox and integration worker regressions."""

from __future__ import annotations

import time

import pytest
from sqlalchemy import select

from backend.extractor.event import SopEvent
from backend.models.database import SessionLocal


@pytest.fixture(autouse=True)
def _ensure_outbox_schema():
    from backend.models import (  # noqa: F401
        audit,
        integration_ack,
        media_ticket,
        outbox,
        record,
        user,
    )
    from backend.models.database import init_db

    init_db()


class FakeDelivery:
    def __init__(self, failures=0):
        self.failures = failures
        self.calls = []

    def deliver_once(self, event_type, payload):
        self.calls.append((event_type, payload))
        if self.failures > 0:
            self.failures -= 1
            return False, ["temporary failure"]
        return True, []


def _clean_outbox():
    from backend.models.outbox import OutboxEvent

    db = SessionLocal()
    try:
        for row in db.scalars(select(OutboxEvent)).all():
            db.delete(row)
        db.commit()
    finally:
        db.close()


def test_record_and_outbox_commit_atomically():
    from backend.main import _save_record
    from backend.models.outbox import OutboxEvent
    from backend.models.record import OperationRecord

    _clean_outbox()
    event = SopEvent(
        sop_id="outbox_atomic",
        step_id="step_1",
        step_name="Step",
        status="completed",
        camera_id="camera-0",
    )
    payload = event.to_dict()

    assert _save_record(
        event,
        outbox_messages=[("sop_event", payload)],
    )

    db = SessionLocal()
    try:
        assert db.query(OperationRecord).filter_by(
            sop_id="outbox_atomic"
        ).count() == 1
        row = db.query(OutboxEvent).filter_by(
            event_id=event.event_id
        ).one()
        assert row.status == "pending"
        assert row.payload["event_id"] == event.event_id
    finally:
        db.close()


def test_database_failure_rolls_back_and_next_record_succeeds(monkeypatch):
    from backend import main as main_mod
    from backend.models.outbox import OutboxEvent

    real_session = main_mod.SessionLocal
    call_count = {"commit": 0}

    def flaky_session_factory():
        db = real_session()
        original_commit = db.commit

        def flaky_commit():
            call_count["commit"] += 1
            if call_count["commit"] == 1:
                raise RuntimeError("database unavailable")
            return original_commit()

        db.commit = flaky_commit
        return db

    _clean_outbox()
    monkeypatch.setattr(main_mod, "SessionLocal", flaky_session_factory)
    first = SopEvent(
        sop_id="outbox_db_fail",
        step_id="step_1",
        step_name="Step",
        status="completed",
    )
    second = SopEvent(
        sop_id="outbox_db_retry",
        step_id="step_1",
        step_name="Step",
        status="completed",
    )

    assert main_mod._save_record(
        first,
        outbox_messages=[("sop_event", first.to_dict())],
    ) is False
    assert main_mod._save_record(
        second,
        outbox_messages=[("sop_event", second.to_dict())],
    ) is True

    db = SessionLocal()
    try:
        assert db.query(OutboxEvent).filter_by(
            event_id=first.event_id
        ).count() == 0
        assert db.query(OutboxEvent).filter_by(
            event_id=second.event_id
        ).count() == 1
    finally:
        db.close()


def test_outbox_retries_and_survives_worker_restart():
    from backend.integrations.outbox import OutboxWorker, enqueue_outbox
    from backend.models.outbox import OutboxEvent

    _clean_outbox()
    db = SessionLocal()
    try:
        row = enqueue_outbox(
            db,
            event_id="retry-event",
            event_type="sop_event",
            payload={"event_id": "retry-event", "status": "completed"},
        )
        db.commit()
        row_id = row.id
    finally:
        db.close()

    failing = FakeDelivery(failures=1)
    worker = OutboxWorker(
        failing,
        SessionLocal,
        max_attempts=3,
        retry_base_seconds=0,
        poll_interval=0.01,
    )
    worker.tick_once()

    db = SessionLocal()
    try:
        assert db.get(OutboxEvent, row_id).status == "pending"
    finally:
        db.close()

    succeeding = FakeDelivery()
    restarted = OutboxWorker(
        succeeding,
        SessionLocal,
        max_attempts=3,
        retry_base_seconds=0,
        poll_interval=0.01,
    )
    restarted.tick_once()

    db = SessionLocal()
    try:
        row = db.get(OutboxEvent, row_id)
        assert row.status == "delivered"
        assert row.delivered_at_epoch is not None
    finally:
        db.close()
    assert succeeding.calls[0][0] == "sop_event"


def test_outbox_dead_letter_store_failure_does_not_stop_worker(tmp_path):
    from backend.integrations.outbox import OutboxWorker, enqueue_outbox
    from backend.models.outbox import OutboxEvent

    class BadDeadLetterStore:
        def append(self, **_kwargs):
            raise OSError("disk full")

    _clean_outbox()
    db = SessionLocal()
    try:
        first = enqueue_outbox(
            db,
            event_id="dead-event",
            event_type="sop_event",
            payload={"event_id": "dead-event"},
        )
        second = enqueue_outbox(
            db,
            event_id="next-event",
            event_type="sop_event",
            payload={"event_id": "next-event"},
        )
        db.commit()
        first_id, second_id = first.id, second.id
    finally:
        db.close()

    delivery = FakeDelivery(failures=10)
    worker = OutboxWorker(
        delivery,
        SessionLocal,
        max_attempts=1,
        retry_base_seconds=0,
        poll_interval=0.01,
        dead_letter_store=BadDeadLetterStore(),
    )
    worker.tick_once(limit=1)
    delivery.failures = 0
    worker.tick_once(limit=1)

    db = SessionLocal()
    try:
        assert db.get(OutboxEvent, first_id).status == "dead"
        assert db.get(OutboxEvent, second_id).status == "delivered"
    finally:
        db.close()
    assert worker.status()["dead_letter_store_failures"] == 1
