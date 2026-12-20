"""Schema, training reorder, runtime sync, and multi-camera regressions."""

from __future__ import annotations

from threading import RLock
from types import SimpleNamespace

import pytest
from pydantic import ValidationError


def test_sop_definition_rejects_empty_duplicate_and_blank_step_ids():
    from backend.sop.schema import SopDefinition, SopStep

    with pytest.raises(ValidationError):
        SopDefinition(sop_id="empty", name="Empty", steps=[])
    with pytest.raises(ValidationError):
        SopDefinition(
            sop_id="dup",
            name="Duplicate",
            steps=[
                SopStep(step_id="same", name="A", order=0),
                SopStep(step_id="same", name="B", order=1),
            ],
        )
    with pytest.raises(ValidationError):
        SopStep(step_id="   ", name="Blank", order=0)


def test_reorder_steps_preserves_every_step_once():
    from fastapi import HTTPException

    import backend.main as main_mod
    from backend.api import training as training_api

    original = [
        {"step_id": "auto_step_1", "name": "one", "order": 0},
        {"step_id": "auto_step_2", "name": "two", "order": 1},
        {"step_id": "auto_step_3", "name": "three", "order": 2},
    ]
    import asyncio

    previous = training_api._analyzed_steps
    try:
        training_api._analyzed_steps = [dict(step) for step in original]
        asyncio.run(training_api.reorder_steps(["auto_step_3"]))
        assert [step["name"] for step in training_api._analyzed_steps] == [
            "three",
            "one",
            "two",
        ]
        assert [step["step_id"] for step in training_api._analyzed_steps] == [
            "auto_step_1",
            "auto_step_2",
            "auto_step_3",
        ]

        training_api._analyzed_steps = [
            {"step_id": "b", "name": "bee", "order": 5},
            {"step_id": "a", "name": "ay", "order": 9},
        ]
        asyncio.run(training_api.reorder_steps(["a", "b"]))
        assert [step["name"] for step in training_api._analyzed_steps] == [
            "ay",
            "bee",
        ]
        assert len({
            step["step_id"] for step in training_api._analyzed_steps
        }) == 2
        with pytest.raises(HTTPException):
            asyncio.run(training_api.reorder_steps(["a", "a"]))
        with pytest.raises(HTTPException):
            asyncio.run(training_api.reorder_steps(["missing"]))
    finally:
        training_api._analyzed_steps = previous


def test_model_manager_updates_shared_current_detector(tmp_path):
    from backend.inference.model_manager import ModelManager

    class FakeDetector:
        is_mock = False
        degradation_reason = None
        model_path = ""

        def load_model(self, path):
            self.model_path = path

    model_file = tmp_path / "new.pt"
    model_file.write_bytes(b"weights")
    current = FakeDetector()
    current.model_path = "old.pt"
    engine = SimpleNamespace(detector=current, detection_gate=RLock())
    manager = ModelManager(FakeDetector)
    manager.set_current_detector(current)
    manager.register_engine(engine)

    assert manager.get_current_detector() is current
    manager.switch_model(str(model_file))

    assert manager.get_current_detector() is engine.detector
    assert engine.detector is not current
    assert engine.detector.model_path == str(model_file.resolve())


def test_sync_replaces_running_instance_when_definition_changes():
    from backend.extractor.event import SopEvent
    from backend.sop.schema import SopDefinition, SopStep, StepRule
    from backend.sop.state_machine import StateMachineEngine
    from backend.main import sync_sop_instances

    old = SopDefinition(
        sop_id="changed",
        name="Old",
        steps=[SopStep(
            step_id="old",
            name="Old",
            order=0,
            rule=StepRule(expected_objects=["person"], confirm_frames=3),
        )],
    )
    new = SopDefinition(
        sop_id="changed",
        name="New",
        steps=[SopStep(
            step_id="new",
            name="New",
            order=0,
            rule=StepRule(expected_objects=["person"], confirm_frames=1),
        )],
    )
    engine = StateMachineEngine(strict_order=True)
    engine.start_sop(old, camera_id="camera-0")
    sync_sop_instances(
        engine,
        {"changed": old},
        ["camera-0"],
        bindings=None,
    )
    unchanged = engine.get_instance("changed", camera_id="camera-0")

    sync_sop_instances(
        engine,
        {"changed": new},
        ["camera-0"],
        bindings=None,
    )
    replaced = engine.get_instance("changed", camera_id="camera-0")

    assert replaced is not unchanged
    assert replaced.definition.name == "New"
    assert replaced.step_statuses["new"].value == "active"


def test_training_save_triggers_live_sop_reload(client, auth_headers, monkeypatch):
    from uuid import uuid4

    import backend.main as main_mod
    from backend.api import training as training_api

    sop_id = f"training_saved_{uuid4().hex[:8]}"
    monkeypatch.setattr(
        training_api,
        "_analyzed_steps",
        [{
            "step_id": "auto_step_1",
            "name": "Saved Step",
            "order": 0,
            "timeout": 30,
            "expected_objects": ["person"],
            "min_confidence": 0.5,
            "required_count": 1,
        }],
    )
    try:
        saved = client.post(
            "/api/training/save",
            headers=auth_headers,
            json={
                "sop_id": sop_id,
                "name": "Training Saved",
                "version": "1.0",
                "description": "live reload",
            },
        )
        assert saved.status_code == 200, saved.text
        listed = client.get("/api/sop/list", headers=auth_headers).json()
        assert sop_id in [item["sop_id"] for item in listed["sops"]]
        assert main_mod.rule_engine._rules.get(sop_id)
    finally:
        client.delete(f"/api/sop/{sop_id}", headers=auth_headers)


def test_multicamera_snapshot_uses_requested_camera(
    client,
    auth_headers,
    monkeypatch,
):
    from backend.api import video as video_api

    class FakeMultiCamera:
        def __init__(self):
            self.requested = []

        def get_frame(self, camera_id):
            self.requested.append(camera_id)
            return None if camera_id == "missing" else object()

    class FakePreprocessor:
        def to_jpeg(self, frame):
            return b"camera-jpeg"

    fake = FakeMultiCamera()
    monkeypatch.setattr(video_api, "_capture", None)
    monkeypatch.setattr(video_api, "_multi_camera", fake)
    monkeypatch.setattr(video_api, "_preprocessor", FakePreprocessor())

    ok = client.get(
        "/video/snapshot?camera_id=camera-2",
        headers=auth_headers,
    )
    assert ok.status_code == 200
    assert ok.content == b"camera-jpeg"
    assert fake.requested == ["camera-2"]

    missing = client.get(
        "/video/snapshot?camera_id=missing",
        headers=auth_headers,
    )
    assert missing.status_code in (404, 503)
