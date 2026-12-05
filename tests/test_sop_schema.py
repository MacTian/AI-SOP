"""Tests for SOP schema definitions."""

import pytest
from pydantic import ValidationError

from backend.sop.schema import SopDefinition, SopStep, StepRule


def test_step_rule_defaults():
    rule = StepRule()
    assert rule.expected_objects == []
    assert rule.min_confidence == 0.5
    assert rule.required_count == 1


def test_step_rule_custom():
    rule = StepRule(expected_objects=["hand", "tool"], min_confidence=0.7, required_count=2)
    assert rule.expected_objects == ["hand", "tool"]
    assert rule.min_confidence == 0.7
    assert rule.required_count == 2


def test_sop_step():
    step = SopStep(step_id="s1", name="Test Step", order=0)
    assert step.step_id == "s1"
    assert step.name == "Test Step"
    assert step.timeout == 300
    assert step.is_optional is False


def test_sop_definition():
    steps = [
        SopStep(step_id="s1", name="Step 1", order=0),
        SopStep(step_id="s2", name="Step 2", order=1),
    ]
    sop = SopDefinition(sop_id="test", name="Test SOP", steps=steps)
    assert sop.sop_id == "test"
    assert len(sop.steps) == 2
    assert sop.max_total_duration == 3600


@pytest.mark.parametrize(
    "field,value",
    [
        ("min_confidence", -0.01),
        ("min_confidence", 1.01),
        ("required_count", 0),
        ("required_count", 101),
        ("confirm_frames", 0),
        ("confirm_frames", 10001),
    ],
)
def test_step_rule_rejects_out_of_range_values(field, value):
    with pytest.raises(ValidationError):
        StepRule(**{field: value})


def test_step_rule_accepts_boundary_values():
    assert StepRule(
        min_confidence=0,
        required_count=1,
        confirm_frames=1,
    )
    assert StepRule(
        min_confidence=1,
        required_count=100,
        confirm_frames=10000,
    )


def test_step_rejects_negative_durations():
    with pytest.raises(ValidationError):
        SopStep(
            step_id="s1",
            name="Step",
            order=0,
            timeout=-1,
        )
    with pytest.raises(ValidationError):
        SopStep(
            step_id="s1",
            name="Step",
            order=0,
            estimated_duration=-1,
        )


def test_definition_rejects_negative_total_duration():
    with pytest.raises(ValidationError):
        SopDefinition(
            sop_id="invalid",
            name="Invalid",
            max_total_duration=-1,
            steps=[],
        )
