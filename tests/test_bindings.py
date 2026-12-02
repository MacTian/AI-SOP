from backend.sop.bindings import BindingManager, SopBinding
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.state_machine import StateMachineEngine


def make_sop(sop_id: str) -> SopDefinition:
    return SopDefinition(
        sop_id=sop_id,
        name=sop_id,
        steps=[
            SopStep(
                step_id="s1",
                name="Step 1",
                order=0,
                rule=StepRule(expected_objects=["person"]),
            )
        ],
    )


def test_binding_manager_roundtrip(tmp_path):
    manager = BindingManager(tmp_path / "bindings.yaml")

    manager.upsert(SopBinding(camera_id="camera-0", sop_id="assembly"))

    assert manager.list_bindings() == [
        SopBinding(camera_id="camera-0", sop_id="assembly")
    ]


def test_binding_manager_upsert_is_idempotent(tmp_path):
    manager = BindingManager(tmp_path / "bindings.yaml")
    binding = SopBinding(camera_id="camera-0", sop_id="assembly")

    manager.upsert(binding)
    manager.upsert(binding)

    assert len(manager.list_bindings()) == 1


def test_binding_manager_delete(tmp_path):
    manager = BindingManager(tmp_path / "bindings.yaml")
    manager.upsert(SopBinding(camera_id="camera-0", sop_id="assembly"))

    assert manager.delete("camera-0", "assembly") is True
    assert manager.list_bindings() == []
    assert manager.delete("camera-0", "assembly") is False


def test_sync_sop_instances_starts_only_bound_sops():
    from backend.main import sync_sop_instances

    engine = StateMachineEngine()
    sops = {
        "assembly": make_sop("assembly"),
        "packaging": make_sop("packaging"),
    }
    bindings = [
        SopBinding(camera_id="camera-0", sop_id="assembly"),
        SopBinding(camera_id="camera-1", sop_id="packaging"),
    ]

    sync_sop_instances(
        engine,
        sops,
        ["camera-0", "camera-1"],
        bindings=bindings,
    )

    states = engine.get_all_states()
    assert len(states) == 2
    assert engine.get_instance("assembly", camera_id="camera-0") is not None
    assert engine.get_instance("packaging", camera_id="camera-1") is not None
    assert engine.get_instance("packaging", camera_id="camera-0") is None


def test_bindings_api_crud(client, auth_headers, tmp_path):
    from backend.api import bindings as bindings_api

    bindings_api.set_manager(BindingManager(tmp_path / "bindings.yaml"))

    created = client.post(
        "/api/bindings/",
        json={"camera_id": "camera-0", "sop_id": "assembly"},
        headers=auth_headers,
    )
    assert created.status_code == 200

    listed = client.get("/api/bindings/", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["bindings"] == [
        {"camera_id": "camera-0", "sop_id": "assembly"}
    ]

    deleted = client.delete(
        "/api/bindings/camera-0/assembly",
        headers=auth_headers,
    )
    assert deleted.status_code == 200
