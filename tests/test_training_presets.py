"""Pinned SHA-256 checks for downloadable training presets."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest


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
        models / "trusted_models.json",
    )
    return datasets, models


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def test_preset_metadata_uses_official_sources_and_hashes():
    from backend.api import yolo_training

    for name, metadata in yolo_training.PRESET_TRAINING_MODELS.items():
        assert metadata["url"].startswith(
            "https://github.com/ultralytics/assets/releases/"
        )
        assert name in metadata["url"]
        assert len(metadata["sha256"]) == 64
        int(metadata["sha256"], 16)


def test_valid_cached_preset_passes_hash_check(tmp_path, monkeypatch):
    from backend.api import yolo_training

    content = b"trusted-preset"
    model = tmp_path / "models" / "yolo26n.pt"
    _write(model, content)
    monkeypatch.setattr(yolo_training, "BASE_DIR", tmp_path)
    monkeypatch.setitem(
        yolo_training.PRESET_TRAINING_MODELS,
        "yolo26n.pt",
        {
            "url": "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt",
            "sha256": _sha(content),
        },
    )

    assert yolo_training._download_pretrained("yolo26n.pt") == str(model)


def test_tampered_cached_preset_is_rejected(tmp_path, monkeypatch):
    from backend.api import yolo_training

    model = tmp_path / "models" / "yolo26n.pt"
    _write(model, b"tampered")
    monkeypatch.setattr(yolo_training, "BASE_DIR", tmp_path)
    monkeypatch.setitem(
        yolo_training.PRESET_TRAINING_MODELS,
        "yolo26n.pt",
        {
            "url": "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt",
            "sha256": _sha(b"expected"),
        },
    )

    with pytest.raises(RuntimeError, match="SHA-256"):
        yolo_training._download_pretrained("yolo26n.pt")
    assert not model.exists()


def test_missing_preset_hash_fails_closed(tmp_path, monkeypatch):
    from backend.api import yolo_training

    monkeypatch.setattr(yolo_training, "BASE_DIR", tmp_path)
    monkeypatch.setitem(
        yolo_training.PRESET_TRAINING_MODELS,
        "yolo26n.pt",
        {
            "url": "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt",
        },
    )

    with pytest.raises(RuntimeError, match="SHA-256"):
        yolo_training._download_pretrained("yolo26n.pt")


def test_downloaded_content_hash_mismatch_is_rejected(tmp_path, monkeypatch):
    from backend.api import yolo_training

    monkeypatch.setattr(yolo_training, "BASE_DIR", tmp_path)
    monkeypatch.setitem(
        yolo_training.PRESET_TRAINING_MODELS,
        "yolo26n.pt",
        {
            "url": "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt",
            "sha256": _sha(b"expected"),
        },
    )

    def fake_download(_url, destination):
        Path(destination).write_bytes(b"bad-download")

    monkeypatch.setattr(
        yolo_training.urllib.request,
        "urlretrieve",
        fake_download,
    )

    with pytest.raises(RuntimeError, match="SHA-256"):
        yolo_training._download_pretrained("yolo26n.pt")


def test_hash_failure_does_not_call_yolo_loader(tmp_path, monkeypatch):
    from backend.api import yolo_training

    loaded = []
    dataset_dir = tmp_path / "dataset"
    (dataset_dir / "images").mkdir(parents=True)
    (dataset_dir / "data.yaml").write_text(
        f"path: {dataset_dir}\ntrain: images\nval: images\nnc: 1\nnames: [x]\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(yolo_training, "_get_device", lambda _value: "cpu")
    monkeypatch.setattr(
        yolo_training,
        "_download_pretrained",
        lambda _name: (_ for _ in ()).throw(RuntimeError("hash mismatch")),
    )
    monkeypatch.setattr(
        yolo_training,
        "_load_yolo_model",
        lambda path: loaded.append(path),
    )
    yolo_training._train_state.update({
        "status": "downloading",
        "_warnings": [],
        "logs": [],
    })

    yolo_training._run_training(
        {
            "model": "yolo26n.pt",
            "epochs": 1,
            "batch": 1,
            "imgsz": 64,
            "lr": 0.01,
            "device": "cpu",
            "dataset_name": "dataset",
            "output_dir": str(tmp_path / "models" / "dataset_1"),
        },
        str(dataset_dir),
    )

    assert loaded == []
    assert yolo_training._train_state["status"] == "error"


def test_registered_model_path_hash_behavior_remains_supported(
    training_dirs,
):
    from backend.api import yolo_training

    _datasets, models = training_dirs
    content = b"registered-model"
    path = models / "registered.pt"
    path.write_bytes(content)
    registry = {
        "models": {
            "registered.pt": {
                "path": "registered.pt",
                "sha256": _sha(content),
            }
        }
    }
    yolo_training.MODEL_REGISTRY_PATH.write_text(
        __import__("json").dumps(registry),
        encoding="utf-8",
    )
    yolo_training.MODELS_DIR = models

    assert yolo_training.resolve_training_model("registered.pt") == str(path)
