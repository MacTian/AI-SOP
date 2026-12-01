from backend.main import sync_sop_instances
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.state_machine import StateMachineEngine


def make_sop():
    return SopDefinition(
        sop_id="test",
        name="Test SOP",
        steps=[
            SopStep(
                step_id="s1",
                name="Step 1",
                order=0,
                rule=StepRule(expected_objects=["person"]),
            )
        ],
    )


def test_sync_sop_instances_starts_one_per_camera():
    engine = StateMachineEngine()

    sync_sop_instances(
        engine,
        {"test": make_sop()},
        ["camera-0", "camera-1"],
    )

    assert len(engine.get_all_states()) == 2
    assert engine.get_instance("test", camera_id="camera-0") is not None
    assert engine.get_instance("test", camera_id="camera-1") is not None


def test_sync_sop_instances_preserves_existing_state():
    engine = StateMachineEngine()
    sops = {"test": make_sop()}
    sync_sop_instances(engine, sops, ["camera-0"])
    existing = engine.get_instance("test", camera_id="camera-0")

    sync_sop_instances(engine, sops, ["camera-0"])

    assert engine.get_instance("test", camera_id="camera-0") is existing
