"""Batch 2 tests: state persistence, history, pagination, metrics."""

import copy

from backend.api import monitor as monitor_api
from backend.config import settings
from backend.extractor.event import SopEvent
from backend.models.database import SessionLocal
from backend.models.record import OperationRecord
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.sop_manager import SopManager
from backend.sop.state_machine import StateMachineEngine, StepStatus
from backend.sop.state_store import SopStateStore


def _definition(version: str = "1.0") -> SopDefinition:
    return SopDefinition(
        sop_id="persist_sop",
        name="Persist SOP",
        version=version,
        max_total_duration=600,
        steps=[
            SopStep(
                step_id="s1",
                name="Step 1",
                order=0,
                timeout=60,
                rule=StepRule(
                    expected_objects=["person"],
                    confirm_frames=1,
                ),
            ),
            SopStep(
                step_id="s2",
                name="Step 2",
                order=1,
                timeout=60,
                rule=StepRule(
                    expected_objects=["tool"],
                    confirm_frames=2,
                ),
            ),
        ],
    )


def _event(step_id: str, camera_id: str = "cam1") -> SopEvent:
    return SopEvent(
        sop_id="persist_sop",
        step_id=step_id,
        step_name=step_id,
        status="detected",
        confidence=0.9,
        camera_id=camera_id,
    )


def test_inflight_sop_state_survives_restart(tmp_path):
    definition = _definition()
    engine = StateMachineEngine(strict_order=True)
    engine.start_sop(definition, camera_id="cam1")
    _, transitions = engine.process_frame_with_transitions(
        "cam1", "persist_sop", [_event("s1")]
    )
    assert transitions[0].new_status is StepStatus.COMPLETED

    store = SopStateStore(tmp_path / "sop_state.json")
    engine.set_on_change(store.save)
    assert store.save(engine) is True
    snapshots = store.load()
    assert len(snapshots) == 1
    original_run_id = engine.get_instance("persist_sop", "cam1").run_id

    restored_engine = StateMachineEngine(strict_order=True)
    result = restored_engine.restore(
        snapshots,
        {"persist_sop": definition},
        allowed_cameras={"cam1"},
    )
    assert result == {"restored": 1, "skipped": 0}
    instance = restored_engine.get_instance("persist_sop", "cam1")
    assert instance.run_id == original_run_id
    assert instance.step_statuses["s1"] is StepStatus.COMPLETED
    assert instance.step_statuses["s2"] is StepStatus.ACTIVE

    # Hit counter restoration: one of two required hits completes the step.
    _, first = restored_engine.process_frame_with_transitions(
        "cam1", "persist_sop", [_event("s2")]
    )
    assert first == []
    _, second = restored_engine.process_frame_with_transitions(
        "cam1", "persist_sop", [_event("s2")]
    )
    assert second[0].new_status is StepStatus.COMPLETED
    assert instance.outcome == "completed"


def test_restore_skips_changed_definition_and_wrong_camera(tmp_path):
    definition = _definition("1.0")
    engine = StateMachineEngine()
    engine.start_sop(definition, camera_id="cam1")
    snapshots = engine.snapshot()

    engine_wrong_cam = StateMachineEngine()
    assert engine_wrong_cam.restore(
        snapshots,
        {"persist_sop": definition},
        allowed_cameras={"cam2"},
    )["restored"] == 0

    engine_changed = StateMachineEngine()
    changed = _definition("2.0")
    assert engine_changed.restore(
        snapshots,
        {"persist_sop": changed},
    )["restored"] == 0
    assert engine_changed.get_all_states() == []

    corrupt = tmp_path / "state.json"
    corrupt.write_text("{not-json", encoding="utf-8")
    assert SopStateStore(corrupt).load() == []


def test_sop_version_history_and_restore(tmp_path):
    manager = SopManager(sop_dir=str(tmp_path / "sops"))
    definition = _definition("1.0")
    manager.save(definition)
    v2 = _definition("2.0")
    v2.name = "Persist SOP v2"
    manager.save(v2)

    history = manager.list_history("persist_sop")
    assert len(history) == 1
    old = manager.load_history("persist_sop", history[0]["history_id"])
    assert old.version == "1.0"
    assert old.name == "Persist SOP"

    manager.restore("persist_sop", history[0]["history_id"])
    current = manager.load("persist_sop")
    assert current.version == "1.0"
    assert current.name == "Persist SOP"
    # Restoring archived v2, so v2 can be recovered later.
    versions = {entry["version"] for entry in manager.list_history("persist_sop")}
    assert {"1.0", "2.0"} <= versions

    try:
        manager.load_history("persist_sop", "../escape.yaml")
    except ValueError:
        pass
    else:
        raise AssertionError("path traversal history id was accepted")


def test_sop_history_api_restore(client, auth_headers, sample_sop_data):
    payload = copy.deepcopy(sample_sop_data)
    payload["sop_id"] = "history_api_sop"
    payload["name"] = "History V1"
    created = client.post("/api/sop/", headers=auth_headers, json=payload)
    assert created.status_code == 200, created.text

    payload["version"] = "2.0"
    payload["name"] = "History V2"
    updated = client.post("/api/sop/", headers=auth_headers, json=payload)
    assert updated.status_code == 200, updated.text

    listed = client.get(
        "/api/sop/history_api_sop/history",
        headers=auth_headers,
    )
    assert listed.status_code == 200
    history = listed.json()["history"]
    assert history
    history_id = history[0]["history_id"]

    restored = client.post(
        f"/api/sop/history_api_sop/history/{history_id}/restore",
        headers=auth_headers,
    )
    assert restored.status_code == 200, restored.text
    current = client.get("/api/sop/history_api_sop", headers=auth_headers)
    assert current.json()["name"] == "History V1"

    deleted = client.delete("/api/sop/history_api_sop", headers=auth_headers)
    assert deleted.status_code == 200


def test_records_pagination_and_export_headers(
    client,
    auth_headers,
    monkeypatch,
):
    monkeypatch.setattr(settings, "export_max_rows", 2)
    db = SessionLocal()
    try:
        for index in range(3):
            db.add(OperationRecord(
                camera_id="default",
                sop_id="pagination_test",
                step_id=f"s{index}",
                step_name=f"Step {index}",
                status="completed",
                confidence=0.9,
                timestamp=None,
            ))
        db.commit()
    finally:
        db.close()

    page = client.get(
        "/api/monitor/records?sop_id=pagination_test&limit=2&offset=1",
        headers=auth_headers,
    )
    assert page.status_code == 200
    data = page.json()
    assert data["total"] == 3
    assert data["limit"] == 2
    assert data["offset"] == 1
    assert len(data["records"]) == 2
    assert data["has_more"] is False

    exported = client.get(
        "/api/monitor/records/export?sop_id=pagination_test&limit=5",
        headers=auth_headers,
    )
    assert exported.status_code == 200
    assert exported.headers["x-export-total"] == "3"
    assert exported.headers["x-export-limit"] == "2"
    assert exported.headers["x-export-truncated"] == "true"
    lines = [line for line in exported.text.splitlines() if line.strip()]
    assert len(lines) == 3  # header + two rows

    db = SessionLocal()
    try:
        db.query(OperationRecord).filter(
            OperationRecord.sop_id == "pagination_test"
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_metrics_and_request_id_headers(client, monkeypatch):
    response = client.get("/health", headers={"X-Request-ID": "test-req-123"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "test-req-123"

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "ai_sop_info" in metrics_resp.text
    assert "ai_sop_uptime_seconds" in metrics_resp.text

    monkeypatch.setattr(settings, "metrics_token", "metrics-secret")
    assert client.get("/metrics").status_code == 401
    assert client.get(
        "/metrics",
        headers={"X-Metrics-Token": "metrics-secret"},
    ).status_code == 200
    assert client.get(
        "/metrics",
        headers={"Authorization": "Bearer metrics-secret"},
    ).status_code == 200
