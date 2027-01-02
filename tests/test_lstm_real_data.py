"""Tests for real-data LSTM training and dataset construction."""

import io
from types import SimpleNamespace

import numpy as np
import pytest

from backend.inference.feature_fusion import FUSED_FEATURE_SIZE
from backend.inference.lstm_trainer import (
    LstmTrainer,
    validate_training_arrays,
)
from backend.training.dataset import build_feature_dataset


def test_validate_training_arrays_rejects_bad_inputs():
    with pytest.raises(ValueError):
        validate_training_arrays(
            np.zeros((2, 4)),
            [0, 1],
            num_classes=2,
            input_size=4,
        )
    with pytest.raises(ValueError):
        validate_training_arrays(
            np.zeros((2, 4, 3)),
            [0, 1],
            num_classes=2,
            input_size=4,
        )
    with pytest.raises(ValueError):
        validate_training_arrays(
            np.full((2, 4, 4), np.nan),
            [0, 1],
            num_classes=2,
            input_size=4,
        )
    with pytest.raises(ValueError):
        validate_training_arrays(
            np.zeros((2, 4, 4)),
            [0, 9],
            num_classes=2,
            input_size=4,
        )
    with pytest.raises(ValueError):
        validate_training_arrays(
            np.zeros((2, 4, 4)),
            [1, 1],
            num_classes=2,
            input_size=4,
        )


def test_build_feature_dataset_windows_and_padding():
    frames = [
        SimpleNamespace(
            timestamp=float(index),
            features=[float(index)] * 4,
        )
        for index in range(6)
    ]
    steps = [
        {
            "order": 0,
            "name": "取件",
            "_start_time": 0.0,
            "_end_time": 1.0,  # only 2 frames -> padded to timesteps=4
        },
        {
            "order": 1,
            "name": "放置",
            "_start_time": 2.0,
            "_end_time": 5.0,  # 4 frames
        },
    ]
    X, y, names = build_feature_dataset(
        frames,
        steps,
        timesteps=4,
        stride=2,
    )
    assert names == ["取件", "放置"]
    assert X.shape[1:] == (4, 4)
    assert set(y.tolist()) == {0, 1}
    assert (y == 0).sum() == 1
    assert (y == 1).sum() >= 1

    with pytest.raises(ValueError):
        build_feature_dataset(frames, [], timesteps=4)
    with pytest.raises(ValueError):
        build_feature_dataset(
            frames + [SimpleNamespace(timestamp=6.0, features=[0.0] * 3)],
            [{
                "order": 0,
                "name": "x",
                "_start_time": 0.0,
                "_end_time": 6.0,
            }],
            timesteps=2,
        )


def test_train_from_arrays_reports_validation_metrics():
    trainer = LstmTrainer(
        num_classes=2,
        input_size=4,
        hidden_size=8,
        epochs=2,
        batch_size=2,
    )
    rng = np.random.default_rng(7)
    X = rng.normal(size=(8, 4, 4)).astype(np.float32)
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    result = trainer.train_from_arrays(
        X,
        y,
        validation_split=0.25,
        class_names=["pick", "place"],
    )
    assert result["status"] == "completed", result
    assert result["source"] == "recorded"
    assert result["training_samples"] == 6
    assert result["validation_samples"] == 2
    assert 0.0 <= result["validation_accuracy"] <= 1.0
    assert len(result["confusion_matrix"]) == 2
    assert result["class_names"] == ["pick", "place"]
    assert trainer.last_evaluation["validation_samples"] == 2


def test_train_from_arrays_rejects_invalid_dataset():
    trainer = LstmTrainer(num_classes=2, input_size=4, epochs=1)
    result = trainer.train_from_arrays(
        np.zeros((2, 4, 4)),
        np.array([0, 1]),
        validation_split=0.5,
        class_names=["only_one"],
    )
    assert result["status"] == "failed"


def test_lstm_train_dataset_endpoint(client, auth_headers):
    rng = np.random.default_rng(11)
    X = rng.normal(size=(6, 3, FUSED_FEATURE_SIZE)).astype(np.float32)
    y = np.array([0, 0, 0, 1, 1, 1], dtype=np.int64)
    buffer = io.BytesIO()
    np.savez_compressed(buffer, X=X, y=y)
    response = client.post(
        "/api/training/lstm/train-dataset",
        headers=auth_headers,
        files={
            "file": ("dataset.npz", buffer.getvalue(), "application/octet-stream")
        },
        data={
            "num_classes": "2",
            "epochs": "1",
            "hidden_size": "16",
            "validation_split": "0.34",
            "class_names": "pick,place",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "completed", payload
    assert payload["validation_samples"] == 2
    assert payload["confusion_matrix"]

    bad = client.post(
        "/api/training/lstm/train-dataset",
        headers=auth_headers,
        files={"file": ("bad.npz", b"not-an-npz", "application/octet-stream")},
        data={"num_classes": "2"},
    )
    assert bad.status_code == 400


def test_recorded_session_export_and_train_endpoints(client, auth_headers):
    from backend.api import training as training_api
    from backend.training.session import TrainingSession

    session = TrainingSession()
    session.start("Recorded SOP", "")
    for index in range(16):
        session.record_frame(
            SimpleNamespace(detections=[]),
            features=np.full(FUSED_FEATURE_SIZE, float(index), dtype=np.float32),
        )
    frames = session.get_frames()
    for index, frame in enumerate(frames):
        frame.timestamp = float(index)
    training_api._session = session
    training_api._analyzed_steps = [
        {
            "step_id": "auto_step_1",
            "name": "pick",
            "order": 0,
            "_start_time": 0.0,
            "_end_time": 7.0,
        },
        {
            "step_id": "auto_step_2",
            "name": "place",
            "order": 1,
            "_start_time": 8.0,
            "_end_time": 15.0,
        },
    ]
    try:
        exported = client.get(
            "/api/training/lstm/session-dataset?timesteps=4&stride=2",
            headers=auth_headers,
        )
        assert exported.status_code == 200, exported.text
        assert int(exported.headers["x-dataset-classes"]) == 2
        with np.load(io.BytesIO(exported.content), allow_pickle=False) as archive:
            assert archive["X"].shape[1:] == (4, FUSED_FEATURE_SIZE)
            assert set(archive["y"].tolist()) == {0, 1}

        trained = client.post(
            "/api/training/lstm/train-session",
            headers=auth_headers,
            data={
                "timesteps": "4",
                "stride": "2",
                "epochs": "1",
                "hidden_size": "8",
                "validation_split": "0.25",
            },
        )
        assert trained.status_code == 200, trained.text
        payload = trained.json()
        assert payload["status"] == "completed", payload
        assert payload["dataset"]["class_names"] == ["pick", "place"]
        assert payload["validation_samples"] >= 2
    finally:
        training_api._session = None
        training_api._analyzed_steps = []
