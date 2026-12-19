"""End-to-end completion record, statistics, and outbox identity tests."""

import uuid

import backend.main as main_mod
from backend.inference.types import Detection, DetectionResult
from backend.models.database import SessionLocal
from backend.models.outbox import OutboxEvent


def _person_result():
    return DetectionResult(
        detections=[
            Detection(
                class_id=0,
                class_name="person",
                confidence=0.95,
                bbox=(0, 0, 10, 10),
            )
        ]
    )


def _emit_detection(result):
    """Invoke the real inference-engine callback installed by the lifespan."""
    callback = main_mod.inference_engine._on_result_callback
    assert callback is not None
    callback(result)


def test_completed_step_is_persisted_once_and_counted_by_stats(
    client,
    auth_headers,
):
    sop_id = f"completion_{uuid.uuid4().hex[:8]}"
    payload = {
        "sop_id": sop_id,
        "name": "Completion Test",
        "version": "1.0",
        "description": "one-step end-to-end completion test",
        "max_total_duration": 600,
        "steps": [
            {
                "step_id": "s1",
                "name": "Step One",
                "order": 0,
                "timeout": 60,
                "rule": {
                    "expected_objects": ["person"],
                    "min_confidence": 0.5,
                    "required_count": 1,
                    "confirm_frames": 3,
                },
            }
        ],
    }
    created = client.post("/api/sop/", json=payload, headers=auth_headers)
    assert created.status_code == 200, created.text

    try:
        started = client.post(
            f"/api/monitor/start/{sop_id}",
            headers=auth_headers,
        )
        assert started.status_code == 200, started.text

        result = _person_result()
        for _ in range(3):
            _emit_detection(result)

        records_resp = client.get(
            f"/api/monitor/records?sop_id={sop_id}",
            headers=auth_headers,
        )
        assert records_resp.status_code == 200
        records = records_resp.json()["records"]
        assert len(records) == 1
        record = records[0]
        assert record["status"] == "completed"
        assert record["confidence"] == 0.95
        assert record["details"]["transition"] == {
            "from": "active",
            "to": "completed",
            "reason": "confirmed",
        }
        event_id = record["details"]["event_id"]
        assert event_id

        stats_resp = client.get(
            f"/api/stats/sop/{sop_id}/completion",
            headers=auth_headers,
        )
        assert stats_resp.status_code == 200
        stats = stats_resp.json()
        assert stats["total_events"] == 1
        assert stats["completed"] == 1
        assert stats["errors"] == 0
        assert stats["timeouts"] == 0
        assert stats["completion_rate"] == 1.0

        db = SessionLocal()
        try:
            outbox = (
                db.query(OutboxEvent)
                .filter(OutboxEvent.event_id == event_id)
                .all()
            )
        finally:
            db.close()
        assert len(outbox) == 1
        assert outbox[0].event_type == "sop_event"
        assert outbox[0].payload["status"] == "completed"
        assert outbox[0].payload["step_status"] == "completed"

        # Further matching frames after completion must not create more rows.
        for _ in range(3):
            _emit_detection(result)
        records_after = client.get(
            f"/api/monitor/records?sop_id={sop_id}",
            headers=auth_headers,
        ).json()["records"]
        assert len(records_after) == 1
        stats_after = client.get(
            f"/api/stats/sop/{sop_id}/completion",
            headers=auth_headers,
        ).json()
        assert stats_after["total_events"] == 1
        assert stats_after["completed"] == 1
    finally:
        client.post(f"/api/monitor/stop/{sop_id}", headers=auth_headers)
        client.delete(f"/api/sop/{sop_id}", headers=auth_headers)
