"""SOP instance outcomes drive completion statistics, not step-event ratios."""

from __future__ import annotations

import time
from uuid import uuid4

import pytest

import backend.main as main_mod
from backend.inference.types import Detection, DetectionResult


@pytest.fixture
def pause_timeout_sweep():
    task = main_mod._timeout_task
    assert task is not None
    main_mod._loop.call_soon_threadsafe(task.cancel)
    time.sleep(0.2)
    yield


def _person_result():
    return DetectionResult(detections=[
        Detection(
            class_id=0,
            class_name="person",
            confidence=0.99,
            bbox=(0, 0, 10, 10),
        )
    ])


def _emit():
    main_mod.inference_engine._on_result_callback(_person_result())


def test_failed_sop_with_completed_later_step_is_not_a_completion(
    client,
    auth_headers,
    pause_timeout_sweep,
):
    from backend.models.database import SessionLocal
    from backend.models.sop_run import SopRun

    sop_id = f"run_failed_{uuid4().hex[:8]}"
    created = client.post(
        "/api/sop/",
        headers=auth_headers,
        json={
            "sop_id": sop_id,
            "name": "Mixed outcome",
            "steps": [
                {
                    "step_id": "required_fail",
                    "name": "Required fails",
                    "order": 0,
                    "timeout": 0,
                    "rule": {
                        "expected_objects": ["chair"],
                        "confirm_frames": 1,
                    },
                },
                {
                    "step_id": "later_ok",
                    "name": "Later completes",
                    "order": 1,
                    "timeout": 60,
                    "rule": {
                        "expected_objects": ["person"],
                        "confirm_frames": 1,
                    },
                },
            ],
        },
    )
    assert created.status_code == 200, created.text
    try:
        started = client.post(
            f"/api/monitor/start/{sop_id}",
            headers=auth_headers,
        )
        assert started.status_code == 200, started.text
        time.sleep(0.01)
        _emit()  # deadline expires required_fail, advances to later_ok
        _emit()  # later_ok completes, but whole SOP outcome is failed
        _emit()  # duplicate terminal frame must not create another run

        stats = client.get(
            f"/api/stats/sop/{sop_id}/completion",
            headers=auth_headers,
        ).json()
        assert stats["terminal_runs"] == 1
        assert stats["completed_runs"] == 0
        assert stats["failed_runs"] == 1
        assert stats["completion_rate"] == 0.0
        assert stats["completed"] == 0
        assert stats["step_completed"] == 1
        assert stats["step_timeouts"] == 1

        db = SessionLocal()
        try:
            runs = db.query(SopRun).filter(SopRun.sop_id == sop_id).all()
            assert len(runs) == 1
            run = runs[0]
            assert run.outcome == "failed"
            assert run.failed_step_ids == ["required_fail"]
            assert run.completed_step_count == 1
            assert run.total_steps == 2
            assert run.definition_version == "1.0"
            assert len(run.definition_hash) == 64
            assert run.finished_at is not None
            assert run.completed_at is None
        finally:
            db.close()
    finally:
        client.post(f"/api/monitor/stop/{sop_id}", headers=auth_headers)
        client.delete(f"/api/sop/{sop_id}", headers=auth_headers)


def test_successful_run_statistics_use_terminal_instance_count(
    client,
    auth_headers,
    pause_timeout_sweep,
):
    from backend.models.database import SessionLocal
    from backend.models.sop_run import SopRun

    sop_id = f"run_success_{uuid4().hex[:8]}"
    created = client.post(
        "/api/sop/",
        headers=auth_headers,
        json={
            "sop_id": sop_id,
            "name": "Successful outcome",
            "steps": [{
                "step_id": "s1",
                "name": "Step 1",
                "order": 0,
                "timeout": 60,
                "rule": {
                    "expected_objects": ["person"],
                    "confirm_frames": 1,
                },
            }],
        },
    )
    assert created.status_code == 200, created.text
    try:
        started = client.post(
            f"/api/monitor/start/{sop_id}",
            headers=auth_headers,
        )
        assert started.status_code == 200, started.text
        _emit()

        stats = client.get(
            f"/api/stats/sop/{sop_id}/completion",
            headers=auth_headers,
        ).json()
        assert stats["terminal_runs"] == 1
        assert stats["completed_runs"] == 1
        assert stats["failed_runs"] == 0
        assert stats["completed"] == 1
        assert stats["completion_rate"] == 1.0
        db = SessionLocal()
        try:
            run = db.query(SopRun).filter(SopRun.sop_id == sop_id).one()
            assert run.outcome == "completed"
            assert run.completed_at is not None
            assert run.failed_step_ids == []
        finally:
            db.close()
    finally:
        client.post(f"/api/monitor/stop/{sop_id}", headers=auth_headers)
        client.delete(f"/api/sop/{sop_id}", headers=auth_headers)
