"""Built-in SOP templates must fail closed until calibrated for a station."""

from pathlib import Path

import pytest
import yaml

from backend.config import settings
from backend.extractor.rule_engine import RuleEngine
from backend.inference.class_mapping import resolve_expected_objects
from backend.inference.gesture_classifier import GestureResult
from backend.inference.types import Detection, DetectionResult
from backend.sop.schema import SopDefinition
from backend.sop.state_machine import StateMachineEngine, StepStatus


ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = ROOT / "sop_definitions" / "templates"
TEMPLATE_IDS = [
    "cable_assembly",
    "electronics_assembly",
    "machine_operation",
    "packaging",
    "quality_inspection",
]


def _template_payload(template_id):
    return yaml.safe_load(
        (TEMPLATE_DIR / f"{template_id}.yaml").read_text(encoding="utf-8")
    )


def _definition(template_id):
    return SopDefinition.model_validate(_template_payload(template_id))


def _load_rules(rule_engine, sop):
    rule_engine.load_rules(
        sop.sop_id,
        [
            {
                "step_id": step.step_id,
                "step_name": step.name,
                "expected_objects": step.rule.expected_objects,
                "expected_gestures": step.rule.expected_gestures,
                "expected_actions": step.rule.expected_actions,
                "min_confidence": step.rule.min_confidence,
                "required_count": step.rule.required_count,
            }
            for step in sop.steps
        ],
    )


def _result_for_step(step):
    count = max(step.rule.required_count, 1)
    names = sorted(resolve_expected_objects(step.rule.expected_objects))
    detections = []
    for index in range(count):
        class_name = names[index % len(names)]
        detections.append(
            Detection(
                class_id=index,
                class_name=class_name,
                confidence=0.99,
                bbox=(index, 0, index + 10, 10),
            )
        )
    return DetectionResult(detections=detections)


def _gestures_for_step(step):
    return [
        GestureResult(
            gesture=gesture,
            confidence=0.99,
            hand_index=index,
        )
        for index, gesture in enumerate(step.rule.expected_gestures)
    ]


def _feed_step(rule_engine, engine, sop, step, *, action=None):
    result = _result_for_step(step)
    gestures = _gestures_for_step(step)
    effective_action = action or step.rule.expected_actions[0]
    for _ in range(step.rule.confirm_frames):
        events = rule_engine.evaluate(
            sop.sop_id,
            result,
            gestures,
            temporal_action=effective_action,
            temporal_confidence=0.99,
        )
        engine.process_frame_with_transitions(
            "camera-0",
            sop.sop_id,
            events,
        )


def test_strict_order_is_the_default_for_compliance_monitoring():
    assert settings.strict_order is True


@pytest.mark.parametrize("template_id", TEMPLATE_IDS)
def test_builtin_templates_are_labeled_examples_with_unique_actions(
    template_id,
):
    raw = _template_payload(template_id)
    assert "示例" in raw["name"]
    assert "标定" in raw["description"] or "校准" in raw["description"]

    sop = _definition(template_id)
    actions = []
    for step in sop.steps:
        assert step.rule.expected_actions, step.step_id
        assert len(step.rule.expected_actions) == 1, step.step_id
        actions.extend(step.rule.expected_actions)
    assert len(actions) == len(sop.steps)
    assert len(set(actions)) == len(actions)


@pytest.mark.parametrize("template_id", TEMPLATE_IDS)
@pytest.mark.parametrize("strict_order", [False, True])
def test_stationary_person_alone_cannot_complete_any_builtin_template(
    template_id,
    strict_order,
):
    sop = _definition(template_id)
    rule_engine = RuleEngine()
    _load_rules(rule_engine, sop)
    engine = StateMachineEngine(strict_order=strict_order)
    instance = engine.start_sop(sop, camera_id="camera-0")
    person = DetectionResult(
        detections=[
            Detection(
                class_id=0,
                class_name="person",
                confidence=0.99,
                bbox=(0, 0, 20, 40),
            )
        ]
    )

    for _ in range(30):
        events = rule_engine.evaluate(
            sop.sop_id,
            person,
            [],
            temporal_action=None,
            temporal_confidence=0.0,
        )
        assert events == []
        engine.process_frame_with_transitions(
            "camera-0",
            sop.sop_id,
            events,
        )

    assert StepStatus.COMPLETED not in instance.step_statuses.values()
    assert StepStatus.SKIPPED not in instance.step_statuses.values()
    assert instance.is_complete is False


@pytest.mark.parametrize("template_id", TEMPLATE_IDS)
def test_step_action_from_a_future_step_cannot_advance_strict_sop(
    template_id,
):
    sop = _definition(template_id)
    assert len(sop.steps) >= 2
    rule_engine = RuleEngine()
    _load_rules(rule_engine, sop)
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")

    future_step = sop.steps[1]
    _feed_step(rule_engine, engine, sop, future_step)

    assert instance.step_statuses[sop.steps[0].step_id] is StepStatus.ACTIVE
    assert instance.step_statuses[future_step.step_id] is StepStatus.PENDING
    assert StepStatus.COMPLETED not in instance.step_statuses.values()
    assert instance.is_complete is False


@pytest.mark.parametrize("template_id", TEMPLATE_IDS)
def test_missing_middle_steps_do_not_let_a_strict_sop_finish(template_id):
    sop = _definition(template_id)
    rule_engine = RuleEngine()
    _load_rules(rule_engine, sop)
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")

    _feed_step(rule_engine, engine, sop, sop.steps[0])

    assert instance.step_statuses[sop.steps[0].step_id] is StepStatus.COMPLETED
    assert instance.step_statuses[sop.steps[1].step_id] is StepStatus.ACTIVE
    assert instance.is_complete is False
    assert StepStatus.COMPLETED not in (
        instance.step_statuses[step.step_id] for step in sop.steps[2:]
    )


@pytest.mark.parametrize("template_id", TEMPLATE_IDS)
def test_calibrated_sequential_actions_complete_the_example_template(
    template_id,
):
    sop = _definition(template_id)
    rule_engine = RuleEngine()
    _load_rules(rule_engine, sop)
    engine = StateMachineEngine(strict_order=True)
    instance = engine.start_sop(sop, camera_id="camera-0")

    for step in sop.steps:
        _feed_step(rule_engine, engine, sop, step)
        assert instance.step_statuses[step.step_id] is StepStatus.COMPLETED

    assert instance.is_complete is True
    assert instance.outcome == "completed"
    assert instance.completed_at is not None
