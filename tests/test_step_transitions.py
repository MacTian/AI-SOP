"""State-machine transition contract used by the runtime persistence layer."""

from backend.extractor.event import SopEvent
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.state_machine import (
    SopInstance,
    StateMachineEngine,
    StepStatus,
    StepTransition,
)


def _sop(*, confirm_frames=2):
    return SopDefinition(
        sop_id="transition_test",
        name="Transition Test",
        steps=[
            SopStep(
                step_id="s1",
                name="Step 1",
                order=0,
                rule=StepRule(
                    expected_objects=["person"],
                    confirm_frames=confirm_frames,
                ),
            ),
            SopStep(
                step_id="s2",
                name="Step 2",
                order=1,
                rule=StepRule(
                    expected_objects=["tool"],
                    confirm_frames=confirm_frames,
                ),
            ),
        ],
    )


def _hit(step_id="s1", camera_id="camera-0"):
    return SopEvent(
        sop_id="transition_test",
        step_id=step_id,
        step_name="Step 1" if step_id == "s1" else "Step 2",
        status="detected",
        confidence=0.9,
        camera_id=camera_id,
    )


def test_pending_event_returns_explicit_activation_transition():
    instance = SopInstance(_sop(), strict_order=True, camera_id="camera-0")

    changed, transition = instance.process_event_with_transition(_hit())

    assert changed is True
    assert isinstance(transition, StepTransition)
    assert transition.previous_status is StepStatus.PENDING
    assert transition.new_status is StepStatus.ACTIVE
    assert transition.reason == "detected"
    assert transition.camera_id == "camera-0"
    assert transition.step_id == "s1"


def test_confirmation_returns_completion_transition_only_at_threshold():
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(_sop(confirm_frames=3), camera_id="camera-0")

    changed, transition = instance.process_event_with_transition(_hit())
    assert changed is False
    assert transition is None

    changed, transition = instance.process_event_with_transition(_hit())
    assert changed is False
    assert transition is None

    changed, transition = instance.process_event_with_transition(_hit())
    assert changed is True
    assert transition is not None
    assert transition.previous_status is StepStatus.ACTIVE
    assert transition.new_status is StepStatus.COMPLETED
    assert transition.reason == "confirmed"
    assert transition.camera_id == "camera-0"
    assert transition.step_id == "s1"
    assert instance.step_statuses["s1"] is StepStatus.COMPLETED
    assert instance.step_statuses["s2"] is StepStatus.ACTIVE


def test_non_current_and_already_finished_steps_have_no_transition():
    instance = SopInstance(_sop(confirm_frames=1), strict_order=True)

    changed, transition = instance.process_event_with_transition(_hit("s2"))
    assert (changed, transition) == (False, None)

    changed, transition = instance.process_event_with_transition(_hit("s1"))
    assert changed is True
    assert transition is not None
    assert transition.new_status is StepStatus.ACTIVE

    changed, transition = instance.process_event_with_transition(_hit("s1"))
    assert changed is True
    assert transition is not None
    assert transition.new_status is StepStatus.COMPLETED

    changed, transition = instance.process_event_with_transition(_hit("s1"))
    assert (changed, transition) == (False, None)

    wrong_sop = _hit("s1")
    wrong_sop.sop_id = "other"
    changed, transition = instance.process_event_with_transition(wrong_sop)
    assert (changed, transition) == (False, None)


def test_process_frame_with_transitions_tracks_hits_and_resets_on_miss():
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(_sop(confirm_frames=2), camera_id="camera-0")

    changes, transitions = engine.process_frame_with_transitions(
        "camera-0", "transition_test", [_hit()]
    )
    assert changes == {"s1": False}
    assert transitions == []

    changes, transitions = engine.process_frame_with_transitions(
        "camera-0", "transition_test", []
    )
    assert changes == {}
    assert transitions == []
    assert instance._consecutive_hits["s1"] == 0

    for _ in range(2):
        changes, transitions = engine.process_frame_with_transitions(
            "camera-0", "transition_test", [_hit()]
        )

    assert changes == {"s1": True}
    assert len(transitions) == 1
    assert transitions[0].new_status is StepStatus.COMPLETED
    assert instance.step_statuses["s1"] is StepStatus.COMPLETED


def test_legacy_process_frame_keeps_its_bool_mapping_shape():
    engine = StateMachineEngine(strict_order=True)
    engine.start_sop(_sop(confirm_frames=1), camera_id="camera-0")

    result = engine.process_frame(
        "camera-0", "transition_test", [_hit()]
    )

    assert result == {"s1": True}


def test_two_hits_for_one_step_return_two_transitions_with_distinct_sources():
    engine = StateMachineEngine(strict_order=False)
    instance = engine.start_sop(
        _sop(confirm_frames=1),
        camera_id="camera-0",
    )
    first_hit = _hit("s2")
    second_hit = _hit("s2")

    changes, transitions = engine.process_frame_with_transitions(
        "camera-0",
        "transition_test",
        [first_hit, second_hit],
    )

    assert changes == {"s2": True}
    assert [transition.new_status for transition in transitions] == [
        StepStatus.ACTIVE,
        StepStatus.COMPLETED,
    ]
    assert transitions[0].source_event is first_hit
    assert transitions[1].source_event is second_hit
    assert instance.step_statuses["s2"] is StepStatus.COMPLETED
