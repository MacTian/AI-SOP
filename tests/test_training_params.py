"""Training start request validation and output-path regressions."""

from __future__ import annotations

import pytest


@pytest.fixture
def start_state(tmp_path, monkeypatch):
    from backend.api import yolo_training

    dataset_dir = tmp_path / "server_dataset"
    dataset_dir.mkdir()
    (dataset_dir / "images").mkdir()
    models = tmp_path / "models"
    models.mkdir()
    monkeypatch.setattr(yolo_training, "MODELS_DIR", models)
    monkeypatch.setattr(
        yolo_training,
        "_create_dataset_snapshot",
        lambda path: path,
    )
    monkeypatch.setattr(
        yolo_training.threading,
        "Thread",
        lambda *args, **kwargs: type(
            "FakeThread",
            (),
            {"start": lambda self: None},
        )(),
    )
    yolo_training._train_state.update({
        "status": "idle",
        "dataset_dir": str(dataset_dir),
        "_uploading": False,
    })
    yield dataset_dir
    yolo_training._train_state["status"] = "idle"
    yolo_training._train_state["_uploading"] = False


@pytest.mark.parametrize(
    "field,value",
    [
        ("epochs", -1),
        ("epochs", 10001),
        ("batch", 0),
        ("batch", 1025),
        ("imgsz", 63),
        ("imgsz", 4097),
        ("lr", 0),
        ("lr", 1.1),
        ("device", "cuda:0"),
        ("device", "gpu-x"),
    ],
)
def test_invalid_training_parameters_return_validation_error(
    client,
    auth_headers,
    start_state,
    field,
    value,
):
    payload = {
        "model": "yolo26n.pt",
        "epochs": 1,
        "batch": 1,
        "imgsz": 64,
        "lr": 0.01,
        "device": "cpu",
    }
    payload[field] = value

    response = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json=payload,
    )

    assert response.status_code in (400, 422)


@pytest.mark.parametrize(
    "dataset_name",
    [
        "/tmp/escaped",
        "..",
        "../escape",
        "..\\escape",
        "C:\\escape",
        "server_dataset_extra",
    ],
)
def test_dataset_name_must_match_server_dataset(
    client,
    auth_headers,
    start_state,
    dataset_name,
):
    response = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={
            "model": "yolo26n.pt",
            "dataset_name": dataset_name,
            "epochs": 1,
        },
    )

    assert response.status_code == 400


def test_valid_bounded_request_starts_training(
    client,
    auth_headers,
    start_state,
):
    response = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={
            "model": "yolo26n.pt",
            "dataset_name": "server_dataset",
            "epochs": 10000,
            "batch": 1024,
            "imgsz": 4096,
            "lr": 1.0,
            "device": "0",
        },
    )

    assert response.status_code == 200, response.text


def test_output_path_cannot_escape_models_dir(start_state, monkeypatch):
    from backend.api import yolo_training

    monkeypatch.setattr(yolo_training, "MODELS_DIR", start_state / "models")
    output = yolo_training.resolve_training_output_dir(
        "../escape_name",
        timestamp=1,
    )

    assert output.is_relative_to(
        (start_state / "models").resolve()
    )
