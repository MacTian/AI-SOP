"""Optional steps, total-duration limits, and terminal SOP outcomes."""

import time
import uuid

import pytest

import backend.main as main_mod
from backend.extractor.event import SopEvent
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.state_machine import (
    StateMachineEngine,
    StepStatus,
)


def _step(
    step_id,
    *,
    order=0,
    timeout=60,
    optional=False,
    confirm_frames=1,
):
    return SopStep(
        step_id=step_id,
        name=step_id,
        order=order,
        timeout=timeout,
        is_optional=optional,
        rule=StepRule(
            expected_objects=["person"],
            confirm_frames=confirm_frames,
        ),
    )


def _sop(steps, *, max_total_duration=3600):
    return SopDefinition(
        sop_id="outcome_test",
        name="Outcome Test",
        steps=steps,
        max_total_duration=max_total_duration,
    )


def _hit(step_id):
    return SopEvent(
        sop_id="outcome_test",
        step_id=step_id,
        step_name=step_id,
        status="detected",
        confidence=0.9,
        camera_id="camera-0",
    )


def test_optional_step_timeout_is_skipped_and_sop_can_still_succeed():
    sop = _sop([
        _step("required_before", order=0),
        _step("optional_middle", order=1, timeout=0, optional=True),
        _step("required_after", order=2),
    ])
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")

    changed, transition = instance.process_event_with_transition(
        _hit("required_before")
    )
    assert changed is True
    assert transition.new_status is StepStatus.COMPLETED
    assert instance.step_statuses["optional_middle"] is StepStatus.ACTIVE

    time.sleep(0.01)
    transitions = engine.check_all_timeouts_detailed()
    assert len(transitions) == 1
    transition, timed_instance = transitions[0]
    assert timed_instance is instance
    assert transition.step_id == "optional_middle"
    assert transition.previous_status is StepStatus.ACTIVE
    assert transition.new_status is StepStatus.SKIPPED
    assert transition.reason == "optional_timeout"
    assert instance.step_statuses["optional_middle"] is StepStatus.SKIPPED
    assert instance.step_statuses["required_after"] is StepStatus.ACTIVE
    assert instance.is_terminal is False

    # A late detection must not revive a skipped optional step.
    changed, late = instance.process_event_with_transition(
        _hit("optional_middle")
    )
    assert (changed, late) == (False, None)
    assert instance.step_statuses["optional_middle"] is StepStatus.SKIPPED

    changed, transition = instance.process_event_with_transition(
        _hit("required_after")
    )
    assert changed is True
    assert transition.new_status is StepStatus.COMPLETED
    assert instance.is_complete is True
    assert instance.is_terminal is True
    assert instance.outcome == "completed"
    assert instance.completed_at is not None
    assert instance.finished_at is not None


def test_last_optional_step_timeout_still_completes_sop():
    sop = _sop([
        _step("required", order=0),
        _step("optional_last", order=1, timeout=0, optional=True),
    ])
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    changed, transition = instance.process_event_with_transition(
        _hit("required")
    )
    assert changed is True
    assert transition.new_status is StepStatus.COMPLETED
    assert instance.step_statuses["optional_last"] is StepStatus.ACTIVE

    time.sleep(0.01)
    transitions = engine.check_all_timeouts_detailed()
    assert len(transitions) == 1
    transition, _ = transitions[0]
    assert transition.new_status is StepStatus.SKIPPED
    assert transition.reason == "optional_timeout"
    assert instance.is_complete is True
    assert instance.is_terminal is True
    assert instance.outcome == "completed"
    assert instance.completed_at is not None
    assert instance.current_step is None


def test_legacy_instance_check_timeouts_finalizes_last_optional_step():
    sop = _sop([
        _step("required", order=0),
        _step("optional_last", order=1, timeout=0, optional=True),
    ])
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    changed, transition = instance.process_event_with_transition(
        _hit("required")
    )
    assert changed is True
    assert transition.new_status is StepStatus.COMPLETED
    assert instance.step_statuses["optional_last"] is StepStatus.ACTIVE

    time.sleep(0.01)
    assert instance.check_timeouts() == []
    assert instance.step_statuses["optional_last"] is StepStatus.SKIPPED
    assert instance.is_complete is True
    assert instance.is_terminal is True
    assert instance.outcome == "completed"
    assert instance.completed_at is not None


def test_required_timeout_is_terminal_failure_without_success_completed_at():
    sop = _sop([
        _step("required_timed_out", order=0, timeout=0),
        _step("required_after", order=1),
    ])
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    time.sleep(0.01)

    transitions = engine.check_all_timeouts_detailed()
    assert len(transitions) == 1
    transition, _ = transitions[0]
    assert transition.step_id == "required_timed_out"
    assert transition.new_status is StepStatus.TIMEOUT
    assert transition.reason == "step_timeout"
    assert instance.step_statuses["required_timed_out"] is StepStatus.TIMEOUT
    assert instance.step_statuses["required_after"] is StepStatus.ACTIVE
    assert instance.is_terminal is False

    changed, transition = instance.process_event_with_transition(
        _hit("required_after")
    )
    assert changed is True
    assert transition.new_status is StepStatus.COMPLETED
    assert instance.is_complete is False
    assert instance.is_terminal is True
    assert instance.outcome == "failed"
    assert instance.completed_at is None
    assert instance.finished_at is not None
    assert instance.current_step is None
    assert instance.get_state_dict()["is_terminal"] is True
    assert instance.get_state_dict()["outcome"] == "failed"


def test_non_strict_optional_timeout_does_not_fail_another_active_step():
    sop = _sop([
        _step("optional_a", order=0, timeout=1, optional=True),
        _step("required_b", order=1, timeout=60),
    ])
    engine = StateMachineEngine(strict_order=False)
    instance = engine.start_sop(sop, camera_id="camera-0")

    changed, transition = instance.process_event_with_transition(
        _hit("required_b")
    )
    assert changed is True
    assert transition.new_status is StepStatus.ACTIVE
    assert instance.step_statuses["optional_a"] is StepStatus.ACTIVE
    assert instance.step_statuses["required_b"] is StepStatus.ACTIVE

    # Make the optional step deterministically expired without sleeping or
    # racing the initial hit against timeout=0.
    instance._step_start_times["optional_a"] = time.time() - 2
    transitions = engine.check_all_timeouts_detailed()
    assert len(transitions) == 1
    transition, _ = transitions[0]
    assert transition.step_id == "optional_a"
    assert transition.new_status is StepStatus.SKIPPED
    assert instance.step_statuses["required_b"] is StepStatus.ACTIVE
    assert instance.is_terminal is False
    assert instance.outcome is None
    assert instance.completed_at is None

    changed, transition = instance.process_event_with_transition(
        _hit("required_b")
    )
    assert changed is True
    assert transition.new_status is StepStatus.COMPLETED
    assert instance.is_complete is True
    assert instance.is_terminal is True
    assert instance.outcome == "completed"


def test_max_total_duration_expires_all_unfinished_steps_once():
    sop = _sop(
        [
            _step("s1", order=0, timeout=60),
            _step("s2", order=1, timeout=60),
        ],
        max_total_duration=1,
    )
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    instance.started_at = time.time() - 2

    transitions = engine.check_all_timeouts_detailed()
    assert len(transitions) == 2
    assert {t.step_id for t, _ in transitions} == {"s1", "s2"}
    assert all(t.new_status is StepStatus.TIMEOUT for t, _ in transitions)
    assert all(
        t.reason == "max_total_duration" for t, _ in transitions
    )
    assert instance.step_statuses == {
        "s1": StepStatus.TIMEOUT,
        "s2": StepStatus.TIMEOUT,
    }
    assert instance.is_terminal is True
    assert instance.is_complete is False
    assert instance.outcome == "failed"
    assert instance.completed_at is None
    assert engine.check_all_timeouts_detailed() == []


def test_zero_max_total_duration_means_unlimited():
    sop = _sop(
        [_step("s1", timeout=60)],
        max_total_duration=0,
    )
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    instance.started_at = time.time() - 100000

    assert engine.check_all_timeouts_detailed() == []
    assert instance.step_statuses["s1"] is StepStatus.ACTIVE
    assert instance.is_terminal is False


def test_expired_step_deadline_rejects_a_hit_before_the_sweep_runs():
    sop = _sop([_step("expired", timeout=0)])
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    time.sleep(0.01)

    changes, transitions = engine.process_frame_with_transitions(
        "camera-0",
        sop.sop_id,
        [_hit("expired")],
    )

    assert changes == {"expired": True}
    assert len(transitions) == 1
    transition = transitions[0]
    assert transition.step_id == "expired"
    assert transition.new_status is StepStatus.TIMEOUT
    assert transition.reason == "step_timeout"
    assert transition.source_event is None
    assert instance.step_statuses["expired"] is StepStatus.TIMEOUT
    assert instance.is_complete is False
    assert instance.is_terminal is True
    assert instance.outcome == "failed"
    assert instance.completed_at is None


def test_expired_total_duration_rejects_a_hit_before_the_sweep_runs():
    sop = _sop([_step("s1", timeout=60)], max_total_duration=1)
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")
    instance.started_at = time.time() - 2

    _, transitions = engine.process_frame_with_transitions(
        "camera-0",
        sop.sop_id,
        [_hit("s1")],
    )

    assert len(transitions) == 1
    transition = transitions[0]
    assert transition.new_status is StepStatus.TIMEOUT
    assert transition.reason == "max_total_duration"
    assert instance.step_statuses["s1"] is StepStatus.TIMEOUT
    assert instance.is_complete is False
    assert instance.is_terminal is True
    assert instance.outcome == "failed"
    assert instance.completed_at is None


@pytest.fixture
def pause_timeout_sweep():
    task = main_mod._timeout_task
    assert task is not None
    main_mod._loop.call_soon_threadsafe(task.cancel)
    time.sleep(0.2)
    yield


def test_timeout_pipeline_persists_skipped_and_timeout_terminal_events(
    client,
    auth_headers,
    pause_timeout_sweep,
):
    sop_id = f"outcome_{uuid.uuid4().hex[:8]}"
    payload = {
        "sop_id": sop_id,
        "name": "Outcome Pipeline",
        "version": "1.0",
        "description": "required timeout followed by optional timeout",
        "max_total_duration": 600,
        "steps": [
            {
                "step_id": "required",
                "name": "Required",
                "order": 0,
                "timeout": 0,
                "rule": {
                    "expected_objects": ["person"],
                    "confirm_frames": 2,
                },
            },
            {
                "step_id": "optional",
                "name": "Optional",
                "order": 1,
                "timeout": 0,
                "is_optional": True,
                "rule": {
                    "expected_objects": ["person"],
                    "confirm_frames": 2,
                },
            },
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

        first = [
            (event, alert)
            for event, alert in main_mod._process_timeouts()
            if event.sop_id == sop_id
        ]
        assert len(first) == 1
        event, alert = first[0]
        assert event.step_id == "required"
        assert event.status == "timeout"
        assert event.details["transition"]["reason"] == "step_timeout"
        assert alert is not None

        second = [
            (event, alert)
            for event, alert in main_mod._process_timeouts()
            if event.sop_id == sop_id
        ]
        assert len(second) == 1
        event, alert = second[0]
        assert event.step_id == "optional"
        assert event.status == "skipped"
        assert event.details["transition"]["reason"] == "optional_timeout"

        state = client.get(
            f"/api/monitor/sop/{sop_id}/state",
            headers=auth_headers,
        ).json()
        assert state["step_statuses"] == {
            "required": "timeout",
            "optional": "skipped",
        }
        assert state["outcome"] == "failed"
        assert state["is_terminal"] is True
        assert state["is_complete"] is False

        records = client.get(
            f"/api/monitor/records?sop_id={sop_id}",
            headers=auth_headers,
        ).json()["records"]
        assert sorted(record["status"] for record in records) == [
            "skipped",
            "timeout",
        ]
        stats = client.get(
            f"/api/stats/sop/{sop_id}/completion",
            headers=auth_headers,
        ).json()
        assert stats["total_events"] == 2
        assert stats["completed"] == 0
        assert stats["timeouts"] == 1
        assert stats["completion_rate"] == 0.0
    finally:
        client.post(f"/api/monitor/stop/{sop_id}", headers=auth_headers)
        client.delete(f"/api/sop/{sop_id}", headers=auth_headers)


def test_frame_deadline_expiry_persists_timeout_instead_of_completion(
    client,
    auth_headers,
    pause_timeout_sweep,
):
    from backend.inference.types import Detection, DetectionResult

    sop_id = f"deadline_{uuid.uuid4().hex[:8]}"
    payload = {
        "sop_id": sop_id,
        "name": "Deadline Before Hit",
        "version": "1.0",
        "description": "a hit arriving after step timeout must not complete",
        "max_total_duration": 600,
        "steps": [
            {
                "step_id": "expired",
                "name": "Expired",
                "order": 0,
                "timeout": 0,
                "rule": {
                    "expected_objects": ["person"],
                    "confirm_frames": 1,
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
        time.sleep(0.01)
        main_mod.inference_engine._on_result_callback(
            DetectionResult(
                detections=[
                    Detection(
                        class_id=0,
                        class_name="person",
                        confidence=0.99,
                        bbox=(0, 0, 10, 10),
                    )
                ]
            )
        )

        state = client.get(
            f"/api/monitor/sop/{sop_id}/state",
            headers=auth_headers,
        ).json()
        assert state["step_statuses"] == {"expired": "timeout"}
        assert state["outcome"] == "failed"
        assert state["is_complete"] is False
        records = client.get(
            f"/api/monitor/records?sop_id={sop_id}",
            headers=auth_headers,
        ).json()["records"]
        assert len(records) == 1
        assert records[0]["status"] == "timeout"
        assert records[0]["details"]["transition"]["reason"] == "step_timeout"
    finally:
        client.post(f"/api/monitor/stop/{sop_id}", headers=auth_headers)
        client.delete(f"/api/sop/{sop_id}", headers=auth_headers)
