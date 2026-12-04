"""Security regressions for dataset upload and trusted training models."""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path

import pytest


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buffer.getvalue()


def _upload(client, auth_headers, content: bytes, dataset_name="security_dataset"):
    return client.post(
        "/api/training/yolo/dataset/upload",
        headers=auth_headers,
        files={"file": ("dataset.zip", content, "application/zip")},
        data={"dataset_name": dataset_name},
    )


@pytest.fixture
def training_dirs(tmp_path, monkeypatch):
    from backend.api import yolo_training

    datasets = tmp_path / "datasets"
    models = tmp_path / "models"
    datasets.mkdir()
    models.mkdir()
    monkeypatch.setattr(yolo_training, "DATASETS_DIR", datasets)
    monkeypatch.setattr(yolo_training, "MODELS_DIR", models)
    monkeypatch.setattr(
        yolo_training,
        "MODEL_REGISTRY_PATH",
        models / "registry.json",
        raising=False,
    )
    return datasets, models


@pytest.mark.parametrize(
    "model_name",
    [
        "images/evil.pt",
        "images/evil.pth",
        "images/evil.pickle",
        "images/evil.onnx",
        "images/evil.engine",
        "images/evil.rknn",
    ],
)
def test_dataset_zip_rejects_model_files(
    client,
    auth_headers,
    training_dirs,
    model_name,
):
    payload = _zip_bytes({
        "images/.keep": b"",
        "labels/.keep": b"",
        model_name: b"not-a-real-model",
    })

    response = _upload(client, auth_headers, payload, "model_payload")

    assert response.status_code == 400
    assert "model" in response.json()["detail"].lower()


def test_dataset_zip_rejects_symlink_member(
    client,
    auth_headers,
    training_dirs,
):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("images/.keep", b"")
        link = zipfile.ZipInfo("images/link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(link, "../../outside")

    response = _upload(client, auth_headers, buffer.getvalue(), "symlink_dataset")

    assert response.status_code == 400
    assert "symlink" in response.json()["detail"].lower()


def test_dataset_zip_rejects_uncompressed_size_limit(
    client,
    auth_headers,
    training_dirs,
    monkeypatch,
):
    from backend.api import yolo_training

    monkeypatch.setattr(
        yolo_training.settings,
        "training_zip_max_uncompressed_bytes",
        1024,
        raising=False,
    )
    payload = _zip_bytes({
        "images/.keep": b"",
        "images/large.jpg": b"\0" * 2048,
    })

    response = _upload(client, auth_headers, payload, "large_dataset")

    assert response.status_code == 400
    assert "uncompressed" in response.json()["detail"].lower()


def test_dataset_zip_rejects_member_count_limit(
    client,
    auth_headers,
    training_dirs,
    monkeypatch,
):
    from backend.api import yolo_training

    monkeypatch.setattr(
        yolo_training.settings,
        "training_zip_max_members",
        2,
        raising=False,
    )
    payload = _zip_bytes({
        "images/one.jpg": b"x",
        "images/two.jpg": b"y",
        "images/three.jpg": b"z",
    })

    response = _upload(client, auth_headers, payload, "many_dataset")

    assert response.status_code == 400
    assert "members" in response.json()["detail"].lower()


def test_dataset_upload_size_limit(
    client,
    auth_headers,
    training_dirs,
    monkeypatch,
):
    from backend.api import yolo_training

    monkeypatch.setattr(
        yolo_training.settings,
        "training_upload_max_bytes",
        128,
        raising=False,
    )
    payload = _zip_bytes({"images/.keep": b"", "images/random.jpg": b"x" * 4096})
    assert len(payload) > 128

    response = _upload(client, auth_headers, payload, "too_large_dataset")

    assert response.status_code == 413
    assert "too large" in response.json()["detail"].lower()


@pytest.mark.parametrize(
    "model_name",
    [
        "/tmp/evil.pt",
        "../evil.pt",
        "..\\evil.pt",
        "\\\\server\\share\\evil.pt",
        "https://example.test/evil.pt",
    ],
)
def test_start_rejects_untrusted_model_paths(
    client,
    auth_headers,
    training_dirs,
    monkeypatch,
    model_name,
):
    from backend.api import yolo_training

    datasets, _models = training_dirs
    dataset_dir = datasets / "current"
    (dataset_dir / "images").mkdir(parents=True)
    started_threads = []

    class FakeThread:
        def __init__(self, *args, **kwargs):
            started_threads.append(self)

        def start(self):
            raise AssertionError("unsafe training thread must not start")

    monkeypatch.setattr(yolo_training.threading, "Thread", FakeThread)
    yolo_training._train_state.update({
        "status": "idle",
        "dataset_dir": str(dataset_dir),
        "model_path": None,
        "result": None,
    })

    response = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={"model": model_name, "epochs": 1},
    )

    assert response.status_code == 400
    assert started_threads == []


def test_trusted_preset_model_remains_accepted(
    training_dirs,
    monkeypatch,
):
    from backend.api import yolo_training

    monkeypatch.setattr(yolo_training, "_download_pretrained", lambda name: name)

    assert yolo_training.resolve_training_model("yolo26n.pt") == "yolo26n.pt"


def test_rejected_model_never_reaches_yolo_loader(
    client,
    auth_headers,
    training_dirs,
    monkeypatch,
):
    from backend.api import yolo_training

    datasets, _models = training_dirs
    dataset_dir = datasets / "current"
    (dataset_dir / "images").mkdir(parents=True)
    loaded = []
    monkeypatch.setattr(
        yolo_training,
        "_load_yolo_model",
        lambda path: loaded.append(path),
        raising=False,
    )
    yolo_training._train_state.update({
        "status": "idle",
        "dataset_dir": str(dataset_dir),
    })

    response = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={"model": "/tmp/evil.pt", "epochs": 1},
    )

    assert response.status_code == 400
    assert loaded == []


def test_duplicate_start_is_rejected_while_downloading(
    client,
    auth_headers,
    training_dirs,
    monkeypatch,
):
    from backend.api import yolo_training

    datasets, _models = training_dirs
    dataset_dir = datasets / "current"
    (dataset_dir / "images").mkdir(parents=True)
    started = []

    class FakeThread:
        def __init__(self, target, args, daemon=True):
            self.target = target
            self.args = args

        def start(self):
            started.append(self)

    monkeypatch.setattr(yolo_training.threading, "Thread", FakeThread)
    monkeypatch.setattr(
        yolo_training,
        "_create_dataset_snapshot",
        lambda path: path,
    )
    yolo_training._train_state.update({
        "status": "idle",
        "dataset_dir": str(dataset_dir),
    })

    first = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={"model": "yolo26n.pt", "epochs": 1},
    )
    second = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={"model": "yolo26n.pt", "epochs": 1},
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert len(started) == 1
    yolo_training._train_state["status"] = "idle"


def test_dataset_upload_is_rejected_during_training(
    client,
    auth_headers,
    training_dirs,
):
    from backend.api import yolo_training

    yolo_training._train_state.update({
        "status": "training",
        "dataset_dir": str(training_dirs[0] / "current"),
    })
    payload = _zip_bytes({
        "images/.keep": b"",
        "labels/.keep": b"",
    })

    response = _upload(client, auth_headers, payload, "new_dataset")

    assert response.status_code == 409
    yolo_training._train_state["status"] = "idle"


def test_training_thread_receives_immutable_snapshot(
    client,
    auth_headers,
    training_dirs,
    tmp_path,
    monkeypatch,
):
    from backend.api import yolo_training

    datasets, _models = training_dirs
    dataset_dir = datasets / "current"
    (dataset_dir / "images").mkdir(parents=True)
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    received = []

    class FakeThread:
        def __init__(self, target, args, daemon=True):
            self.target = target
            self.args = args

        def start(self):
            received.append(self.args)

    monkeypatch.setattr(yolo_training.threading, "Thread", FakeThread)
    monkeypatch.setattr(
        yolo_training,
        "_create_dataset_snapshot",
        lambda path: snapshot,
    )
    yolo_training._train_state.update({
        "status": "idle",
        "dataset_dir": str(dataset_dir),
    })

    response = client.post(
        "/api/training/yolo/start",
        headers=auth_headers,
        json={"model": "yolo26n.pt", "epochs": 1},
    )

    assert response.status_code == 200, response.text
    assert received
    assert received[0][1] == str(snapshot)
    yolo_training._train_state["status"] = "idle"
