"""Focused regressions for the post-v0.3.1 audit findings."""

from __future__ import annotations

import pytest


def test_dataset_snapshot_remap_does_not_modify_original_files(
    tmp_path,
    monkeypatch,
):
    from backend.api import yolo_training

    source = tmp_path / "dataset"
    labels = source / "labels"
    images = source / "images"
    labels.mkdir(parents=True)
    images.mkdir(parents=True)
    original_label = "5 0.500000 0.500000 0.200000 0.200000\n"
    original_yaml = "path: old\nnc: 6\nnames: ['a', 'b', 'c', 'd', 'e', 'f']\n"
    (labels / "sample.txt").write_text(original_label, encoding="utf-8")
    (source / "data.yaml").write_text(original_yaml, encoding="utf-8")
    (images / "sample.jpg").write_bytes(b"fake-image")
    monkeypatch.setattr(yolo_training, "DATASETS_DIR", tmp_path / "dataset-store")

    snapshot = yolo_training._create_dataset_snapshot(source)
    yolo_training._remap_labels_if_needed(snapshot, snapshot / "data.yaml")

    assert (labels / "sample.txt").read_text(encoding="utf-8") == original_label
    assert (source / "data.yaml").read_text(encoding="utf-8") == original_yaml
    assert (snapshot / "labels" / "sample.txt").read_text(
        encoding="utf-8"
    ).startswith("0 ")


def test_default_confirm_frames_setting_controls_new_rules(
    tmp_path,
    monkeypatch,
):
    from backend.config import settings
    from backend.sop.schema import StepRule
    from backend.sop.sop_manager import SopManager

    monkeypatch.setattr(settings, "default_confirm_frames", 5)
    assert StepRule().confirm_frames == 5

    path = tmp_path / "configured.yaml"
    path.write_text(
        "\n".join([
            "sop_id: configured",
            "name: Configured",
            "steps:",
            "  - step_id: s1",
            "    name: Step 1",
            "    order: 0",
            "    rule:",
            "      expected_objects: [person]",
            "  - step_id: s2",
            "    name: Step 2",
            "    order: 1",
            "    rule:",
            "      expected_objects: [person]",
            "      confirm_frames: 7",
        ]),
        encoding="utf-8",
    )
    sop = SopManager(sop_dir=str(tmp_path)).load("configured")
    assert sop.steps[0].rule.confirm_frames == 5
    assert sop.steps[1].rule.confirm_frames == 7


def test_alert_store_failure_does_not_raise_into_detection_pipeline():
    from backend.alert.manager import AlertManager, AlertRule
    from backend.extractor.event import SopEvent

    class FailingStore:
        def list_rules(self):
            return []

        def list_alerts(self):
            raise AssertionError("startup must not load all alert history")

        def list_alert_states(self):
            return {}

        def next_alert_number(self):
            raise AssertionError("persistent IDs come from database rows")

        def add_alert(self, alert):
            raise RuntimeError("alert table unavailable")

        def save_alert_state(self, key, last_time, repeat_count):
            raise RuntimeError("alert state table unavailable")

    callbacks = []
    manager = AlertManager(store=FailingStore())
    manager.set_callback(callbacks.append)
    alert = manager.process_event(SopEvent(
        sop_id="assembly",
        step_id="s1",
        step_name="Step 1",
        status="timeout",
        camera_id="camera-0",
    ))

    assert alert is not None
    assert alert.alert_id.startswith("alert-unsaved-")
    assert callbacks == [alert]
    assert manager.persistence_failures == 2
    assert "alert state table unavailable" in manager.last_persistence_error


def test_modbus_write_raises_on_exception_response():
    from bridge.clients import ModbusTagClient

    class ErrorResponse:
        def isError(self):
            return True

    class ErrorServer:
        def write_register(self, *args, **kwargs):
            return ErrorResponse()

    client = ModbusTagClient("127.0.0.1")
    client._client = ErrorServer()
    with pytest.raises(RuntimeError, match="Modbus write failed"):
        client.write(100, 1)


def test_alert_store_failure_does_not_drop_main_terminal_record(
    client,
    auth_headers,
    monkeypatch,
):
    import time
    from uuid import uuid4

    import backend.main as main_mod
    from backend.inference.types import Detection, DetectionResult

    task = main_mod._timeout_task
    assert task is not None
    main_mod._loop.call_soon_threadsafe(task.cancel)
    time.sleep(0.2)

    sop_id = f"alert_fail_{uuid4().hex[:8]}"
    created = client.post(
        "/api/sop/",
        headers=auth_headers,
        json={
            "sop_id": sop_id,
            "name": "Alert Store Failure",
            "steps": [{
                "step_id": "expired",
                "name": "Expired",
                "order": 0,
                "timeout": 0,
                "rule": {
                    "expected_objects": ["person"],
                    "confirm_frames": 1,
                },
            }],
        },
    )
    assert created.status_code == 200, created.text

    def fail_alert_write(_alert):
        raise RuntimeError("simulated alert table failure")

    monkeypatch.setattr(
        main_mod.alert_manager._store,
        "add_alert",
        fail_alert_write,
    )
    before_failures = main_mod.alert_manager.persistence_failures
    try:
        started = client.post(
            f"/api/monitor/start/{sop_id}",
            headers=auth_headers,
        )
        assert started.status_code == 200, started.text
        time.sleep(0.01)
        main_mod.inference_engine._on_result_callback(
            DetectionResult(detections=[
                Detection(
                    class_id=0,
                    class_name="person",
                    confidence=0.99,
                    bbox=(0, 0, 10, 10),
                )
            ])
        )

        assert main_mod.alert_manager.persistence_failures == before_failures + 1
        records = client.get(
            f"/api/monitor/records?sop_id={sop_id}",
            headers=auth_headers,
        ).json()["records"]
        assert len(records) == 1
        assert records[0]["status"] == "timeout"
    finally:
        client.post(f"/api/monitor/stop/{sop_id}", headers=auth_headers)
        for _attempt in range(5):
            try:
                client.delete(f"/api/sop/{sop_id}", headers=auth_headers)
                break
            except Exception:
                time.sleep(0.2)
