"""Offline demo asset and Compose contract tests."""

import subprocess
import sys
from pathlib import Path

import cv2
import yaml

from backend import main as main_module
from backend.extractor.event import SopEvent
from backend.main import restart_demo_sop_if_complete
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.state_machine import StateMachineEngine, StepStatus


ROOT = Path(__file__).resolve().parent.parent


def test_demo_video_generator_creates_readable_video(tmp_path):
    output = tmp_path / "demo.mp4"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "generate_demo_video.py"),
            "--output",
            str(output),
            "--width",
            "160",
            "--height",
            "90",
            "--fps",
            "4",
            "--seconds",
            "1",
        ],
        check=True,
        cwd=ROOT,
    )

    capture = cv2.VideoCapture(str(output))
    assert capture.isOpened()
    frames = 0
    while True:
        ok, _ = capture.read()
        if not ok:
            break
        frames += 1
    capture.release()
    assert frames >= 3


def test_demo_compose_is_offline_and_isolated():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8")
    )
    service = compose["services"]["sop-monitor"]
    environment = service["environment"]

    assert service["build"]["args"]["INFERENCE_BACKEND"] == "mock"
    assert "devices" not in service
    assert environment["SOP_DEMO_MODE"] == "true"
    assert environment["SOP_INFERENCE_BACKEND"] == "mock"
    assert environment["SOP_INFERENCE_STRICT"] == "false"
    assert environment["SOP_ALLOW_MOCK_INFERENCE"] == "true"
    assert environment["SOP_CAMERA_DEVICE"] == "/app/samples/demo.mp4"
    assert environment["SOP_CAMERA_LOOP_FILE"] == "true"
    assert environment["SOP_STRICT_ORDER"] == "true"
    assert environment["SOP_SOP_DIR"] == "/app/demo/sop_definitions"
    assert environment["SOP_BINDINGS_PATH"] == "/app/demo/bindings.yaml"
    assert environment["SOP_DEMO_REPEAT_SOP"] == "true"
    assert service["volumes"] == ["sop-demo-db:/app/data"]


def test_demo_sop_and_binding_match():
    sop = yaml.safe_load(
        (ROOT / "demo" / "sop_definitions" / "demo.yaml").read_text(
            encoding="utf-8"
        )
    )
    binding = yaml.safe_load(
        (ROOT / "demo" / "bindings.yaml").read_text(encoding="utf-8")
    )

    assert sop["sop_id"] == "demo"
    assert len(sop["steps"]) == 2
    assert [
        step["rule"]["confirm_frames"] for step in sop["steps"]
    ] == [6, 6]
    assert not (ROOT / "sop_definitions" / "demo.yaml").exists()
    assert binding == {
        "bindings": [
            {"camera_id": "default", "sop_id": "demo"},
        ]
    }


def test_demo_sop_progresses_one_step_at_a_time():
    payload = yaml.safe_load(
        (ROOT / "demo" / "sop_definitions" / "demo.yaml").read_text(
            encoding="utf-8"
        )
    )
    sop = SopDefinition.model_validate(payload)
    engine = StateMachineEngine(strict_order=True)
    engine.start_sop(sop, camera_id="default")
    events = [
        SopEvent(
            sop_id="demo",
            step_id="detect_person",
            step_name="检测操作员",
            status="detected",
        ),
        SopEvent(
            sop_id="demo",
            step_id="detect_tool",
            step_name="确认工具",
            status="detected",
        ),
    ]

    for _ in range(5):
        engine.process_frame("default", "demo", events)
    instance = engine.get_instance("demo", camera_id="default")
    assert instance.step_statuses["detect_person"] == StepStatus.ACTIVE
    assert instance.step_statuses["detect_tool"] == StepStatus.PENDING

    engine.process_frame("default", "demo", events)
    instance = engine.get_instance("demo", camera_id="default")
    assert instance.step_statuses["detect_person"] == StepStatus.COMPLETED
    assert instance.step_statuses["detect_tool"] == StepStatus.ACTIVE

    for _ in range(5):
        engine.process_frame("default", "demo", events)
    assert instance.is_complete is True


def test_demo_sop_restarts_only_after_explicit_opt_in(monkeypatch):
    sop = SopDefinition(
        sop_id="demo",
        name="Demo",
        steps=[
            SopStep(
                step_id="s1",
                name="Step 1",
                order=0,
                rule=StepRule(
                    expected_objects=["person"],
                    confirm_frames=1,
                ),
            )
        ],
    )
    engine = StateMachineEngine()
    instance = engine.start_sop(sop, camera_id="default")
    instance.complete_step("s1")
    assert instance.is_complete is True
    completed_at = instance.completed_at
    assert completed_at is not None
    broadcasts = []
    monkeypatch.setattr(
        main_module,
        "_broadcast",
        lambda event_type, payload: broadcasts.append((event_type, payload)),
    )

    disabled_by_demo_mode = restart_demo_sop_if_complete(
        engine,
        {"demo": sop},
        "default",
        "demo",
        demo_mode=False,
        repeat_demo_sop=True,
        repeat_delay_seconds=0.0,
        now=completed_at + 10,
    )
    assert disabled_by_demo_mode is False
    assert engine.get_instance("demo", camera_id="default") is instance

    disabled_before_delay = restart_demo_sop_if_complete(
        engine,
        {"demo": sop},
        "default",
        "demo",
        demo_mode=True,
        repeat_demo_sop=True,
        repeat_delay_seconds=3.0,
        now=completed_at + 2.9,
    )
    assert disabled_before_delay is False
    assert engine.get_instance("demo", camera_id="default") is instance
    assert broadcasts == []

    restarted = restart_demo_sop_if_complete(
        engine,
        {"demo": sop},
        "default",
        "demo",
        demo_mode=True,
        repeat_demo_sop=True,
        repeat_delay_seconds=3.0,
        now=completed_at + 3.0,
    )
    assert restarted is True
    assert engine.get_instance("demo", camera_id="default").is_complete is False
    assert broadcasts == [
        (
            "sop_state",
            {
                "sop_id": "demo",
                "camera_id": "default",
                "status": "restarted",
            },
        )
    ]
