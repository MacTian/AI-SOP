"""YOLO model training API: upload dataset, train, download model."""

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import stat
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from backend.api.auth import enforce_access
from backend.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/training/yolo", tags=["YOLO Training"], dependencies=[Depends(enforce_access)])

# Training state (thread-safe via lock)
_train_lock = threading.Lock()
_model_manager = None
_train_state = {
    "status": "idle",  # idle | downloading | training | completed | stopped | error
    "current_epoch": 0,
    "total_epochs": 0,
    "latest_metrics": None,
    "logs": [],
    "log_count": 0,       # total lines ever logged (for offset tracking)
    "result": None,
    "model_path": None,
    "dataset_dir": None,
    "_stop_flag": False,
    "_thread": None,
    "_last_progress_time": None,  # timestamp of last epoch / log activity
    "_start_time": None,
    "_warnings": [],       # stall / issue hints for the frontend
    "_uploading": False,
}


def set_model_manager(manager) -> None:
    global _model_manager
    _model_manager = manager

# Base directories
BASE_DIR = Path(__file__).parent.parent.parent
DATASETS_DIR = BASE_DIR / "datasets"

# Trained models output directory.
# Default to WSL2 native filesystem to avoid intermittent NTFS permission errors
# caused by Windows Defender real-time scanning locking files during writes.
# Override with SOP_MODELS_DIR env var to use a different location.
import tempfile as _tmp
_env_models = os.environ.get("SOP_MODELS_DIR")
if _env_models:
    MODELS_DIR = Path(_env_models)
else:
    # Use WSL2 native tmpfs — fast and no NTFS issues
    MODELS_DIR = Path(_tmp.gettempdir()) / "sop_trained_models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)
MODEL_REGISTRY_PATH = Path(settings.model_registry_path)

_PRESET_RELEASE_BASE = (
    "https://github.com/ultralytics/assets/releases/download/v8.4.0"
)
PRESET_TRAINING_MODELS = {
    "yolo26n.pt": {
        "url": f"{_PRESET_RELEASE_BASE}/yolo26n.pt",
        "sha256": "9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef",
    },
    "yolo26s.pt": {
        "url": f"{_PRESET_RELEASE_BASE}/yolo26s.pt",
        "sha256": "646f8bc3fe0a656803d95c294f7852321748cb29d13466a1af8862e2db384a1b",
    },
    "yolo26m.pt": {
        "url": f"{_PRESET_RELEASE_BASE}/yolo26m.pt",
        "sha256": "401cea9ab23ad19246ff7744859816bc599f350e93c9dd30367b6f0a0745d0b7",
    },
    "yolov8n.pt": {
        "url": f"{_PRESET_RELEASE_BASE}/yolov8n.pt",
        "sha256": "f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36",
    },
    "yolov8s.pt": {
        "url": f"{_PRESET_RELEASE_BASE}/yolov8s.pt",
        "sha256": "1f47a78bf100391c2a140b7ac73a1caae18c32779be7d310658112f7ac9aa78a",
    },
    "yolov8m.pt": {
        "url": f"{_PRESET_RELEASE_BASE}/yolov8m.pt",
        "sha256": "5d4a90cdc7a21786cc59cd19778e9eafff836df9e2da32524737c7ee6efe4fe5",
    },
}
BLOCKED_ARCHIVE_SUFFIXES = frozenset({
    ".pt",
    ".pth",
    ".pkl",
    ".pickle",
    ".onnx",
    ".engine",
    ".rknn",
    ".bin",
    ".joblib",
})
TRAINING_ACTIVE_STATUSES = frozenset({"downloading", "training", "stopping"})
_UPLOAD_CHUNK_SIZE = 1024 * 1024

# China mirror for Ultralytics models
CHINA_MIRROR = "https://pypi.tuna.tsinghua.edu.cn"
ULTRALYTICS_MIRROR = "https://ghfast.top/https://github.com"


def _log(msg: str):
    ts = time.strftime('%H:%M:%S')
    _train_state["logs"].append(f"[{ts}] {msg}")
    _train_state["log_count"] = len(_train_state["logs"])
    _train_state["_last_progress_time"] = time.time()
    logger.info(msg)


def _stop_requested():
    return _train_state["_stop_flag"]


_DATASET_NAME_RE = re.compile(r'^[a-zA-Z0-9_-]+$')


class TrainingStartRequest(BaseModel):
    """Validated training start parameters."""

    model: str = "yolo26n.pt"
    dataset_name: str | None = None
    epochs: int = Field(default=50, ge=1, le=10000)
    batch: int = Field(default=16, ge=1, le=1024)
    imgsz: int = Field(default=640, ge=64, le=4096)
    lr: float = Field(default=0.01, gt=0, le=1)
    device: str = "cpu"

    @field_validator("device")
    @classmethod
    def validate_device(cls, value: str) -> str:
        value = value.strip().lower()
        if value == "cpu" or re.fullmatch(r"\d+", value):
            return value
        raise ValueError("device must be 'cpu' or a non-negative GPU index")


def resolve_training_output_dir(
    dataset_name: str,
    *,
    timestamp: int | None = None,
) -> Path:
    """Derive a safe output directory beneath the service model root."""
    safe_name = re.sub(
        r"[^a-zA-Z0-9_-]",
        "_",
        Path(dataset_name).name,
    )[:64] or "dataset"
    root = MODELS_DIR.resolve()
    candidate = (
        root / f"{safe_name}_{int(time.time()) if timestamp is None else timestamp}"
    ).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("Training output path escapes the model directory")
    return candidate


def resolve_training_model(model_name: str) -> str:
    """Resolve a preset model or a path registered as service-owned."""
    if not isinstance(model_name, str):
        raise ValueError("Training model must be a string")
    raw = model_name.strip()
    if not raw:
        raise ValueError("Training model is required")
    if raw in PRESET_TRAINING_MODELS:
        return raw

    parsed = urlparse(raw)
    if parsed.scheme or parsed.netloc:
        raise ValueError("URLs are not allowed as training models")
    if raw.startswith(("/", "\\")) or ".." in Path(raw).parts or "..\\" in raw:
        raise ValueError("Absolute and parent-relative model paths are forbidden")

    candidate_name = Path(raw)
    if candidate_name.name != raw or candidate_name.suffix.lower() != ".pt":
        raise ValueError("Only registered .pt models under the model registry are allowed")

    registry = _read_model_registry()
    entry = registry.get(raw)
    if not isinstance(entry, dict):
        raise ValueError("Training model is not registered")

    relative_path = str(entry.get("path") or raw)
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Model registry path is unsafe")

    trusted_root = MODELS_DIR.resolve()
    candidate = (trusted_root / relative).resolve()
    if not candidate.is_relative_to(trusted_root):
        raise ValueError("Training model escapes the service model directory")
    if not candidate.is_file():
        raise ValueError("Registered training model does not exist")

    expected_hash = str(entry.get("sha256") or "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise ValueError("Registered training model is missing a valid SHA-256")
    actual_hash = _sha256_file(candidate)
    if actual_hash != expected_hash:
        raise ValueError("Registered training model failed integrity validation")
    return str(candidate)


def _read_model_registry() -> dict:
    if not MODEL_REGISTRY_PATH.exists():
        return {}
    try:
        data = json.loads(MODEL_REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("Model registry is unreadable") from exc
    models = data.get("models", data)
    if not isinstance(models, dict):
        raise ValueError("Model registry format is invalid")
    return models


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_UPLOAD_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def _save_upload_limited(file: UploadFile, destination: Path) -> int:
    total = 0
    limit = max(int(settings.training_upload_max_bytes), 1)
    with destination.open("wb") as handle:
        while True:
            chunk = await file.read(_UPLOAD_CHUNK_SIZE)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise HTTPException(
                    status_code=413,
                    detail="Uploaded dataset ZIP is too large",
                )
            handle.write(chunk)
    return total


def _validate_zip_member(info: zipfile.ZipInfo, dataset_dir: Path) -> int:
    normalized = info.filename.replace("\\", "/")
    pure = Path(normalized)
    if (
        normalized.startswith("/")
        or (len(normalized) > 1 and normalized[1] == ":")
        or ".." in pure.parts
    ):
        raise HTTPException(
            status_code=400,
            detail=f"ZIP contains unsafe path: {info.filename}",
        )

    member_path = (dataset_dir / normalized).resolve()
    if not member_path.is_relative_to(dataset_dir.resolve()):
        raise HTTPException(
            status_code=400,
            detail=f"ZIP contains unsafe path: {info.filename}",
        )

    mode = info.external_attr >> 16
    if stat.S_ISLNK(mode):
        raise HTTPException(
            status_code=400,
            detail=f"ZIP contains a symlink: {info.filename}",
        )
    if info.flag_bits & 0x1:
        raise HTTPException(status_code=400, detail="Encrypted ZIPs are not supported")
    if Path(normalized).suffix.lower() in BLOCKED_ARCHIVE_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"ZIP contains a forbidden model file: {info.filename}",
        )
    return max(int(info.file_size), 0)


def _extract_zip_safely(zip_path: Path, staging_dir: Path) -> int:
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            members = zf.infolist()
            if len(members) > int(settings.training_zip_max_members):
                raise HTTPException(
                    status_code=400,
                    detail="ZIP contains too many members",
                )

            total_uncompressed = 0
            for info in members:
                size = _validate_zip_member(info, staging_dir)
                total_uncompressed += size
                if (
                    total_uncompressed
                    > int(settings.training_zip_max_uncompressed_bytes)
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="ZIP uncompressed size exceeds the configured limit",
                    )
                compressed = max(int(info.compress_size), 1)
                ratio = size / compressed
                if (
                    size > 1024 * 1024
                    and ratio > float(settings.training_zip_max_compression_ratio)
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="ZIP compression ratio exceeds the configured limit",
                    )

            free_bytes = shutil.disk_usage(staging_dir.parent).free
            required = (
                total_uncompressed
                + int(settings.training_min_free_bytes)
            )
            if free_bytes < required:
                raise HTTPException(
                    status_code=507,
                    detail="Insufficient disk space for dataset extraction",
                )
            zf.extractall(staging_dir)
            return total_uncompressed
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail="Invalid ZIP file") from exc


def _commit_staged_dataset(staging_dir: Path, dataset_dir: Path) -> None:
    backup_dir = dataset_dir.with_name(
        f".{dataset_dir.name}.{uuid4().hex}.backup"
    )
    had_existing = dataset_dir.exists()
    if had_existing:
        dataset_dir.replace(backup_dir)
    try:
        staging_dir.replace(dataset_dir)
    except Exception:
        if had_existing and backup_dir.exists() and not dataset_dir.exists():
            backup_dir.replace(dataset_dir)
        raise
    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)


@router.post("/dataset/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form("sop_dataset"),
):
    with _train_lock:
        if (
            _train_state["status"] in TRAINING_ACTIVE_STATUSES
            or _train_state.get("_uploading", False)
        ):
            raise HTTPException(
                status_code=409,
                detail="Training runtime is busy",
            )
        _train_state["_uploading"] = True
    try:
        return await _store_dataset(file, dataset_name)
    finally:
        with _train_lock:
            _train_state["_uploading"] = False


async def _store_dataset(file: UploadFile, dataset_name: str):
    """Upload a YOLO-format dataset as ZIP file."""
    if not _DATASET_NAME_RE.match(dataset_name):
        raise HTTPException(status_code=400, detail="Invalid dataset name")

    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    dataset_dir = (DATASETS_DIR / dataset_name).resolve()
    if not dataset_dir.is_relative_to(DATASETS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid dataset name")

    zip_path = DATASETS_DIR / f"{dataset_name}.zip"
    staging_dir = DATASETS_DIR / f".{dataset_name}.{uuid4().hex}.tmp"
    try:
        await _save_upload_limited(file, zip_path)
        staging_dir.mkdir(parents=False)
        try:
            await asyncio.wait_for(
                asyncio.to_thread(
                    _extract_zip_safely,
                    zip_path,
                    staging_dir,
                ),
                timeout=float(settings.training_zip_extract_timeout_seconds),
            )
        except TimeoutError as exc:
            raise HTTPException(
                status_code=408,
                detail="Dataset extraction timed out",
            ) from exc

        images_dir = staging_dir / "images"
        if not images_dir.exists():
            for sub in staging_dir.iterdir():
                if sub.is_dir() and (sub / "images").exists():
                    images_dir = sub / "images"
                    break
        if not images_dir.exists():
            raise HTTPException(
                status_code=400,
                detail="Dataset must contain an 'images/' directory",
            )

        _commit_staged_dataset(staging_dir, dataset_dir)
    finally:
        zip_path.unlink(missing_ok=True)
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)

    images_dir = dataset_dir / "images"
    labels_dir = dataset_dir / "labels"
    data_yaml = dataset_dir / "data.yaml"
    if not images_dir.exists():
        for sub in dataset_dir.iterdir():
            if sub.is_dir() and (sub / "images").exists():
                images_dir = sub / "images"
                labels_dir = sub / "labels"
                data_yaml = sub / "data.yaml"
                break

    if not data_yaml.exists():
        names, needs_remap = _detect_classes(dataset_dir, labels_dir)
        is_segmentation = _detect_segmentation(labels_dir)
        names_str = ", ".join(f"'{n}'" for n in names)
        yaml_content = f"""# Auto-generated data.yaml
path: {dataset_dir}
train: images
val: images
nc: {len(names)}
names: [{names_str}]
"""
        if is_segmentation:
            yaml_content += "# Format: segmentation (polygon)\n"
        if needs_remap:
            yaml_content += (
                "# WARNING: Label class IDs are not 0-indexed; "
                "they will be remapped during training\n"
            )
        data_yaml.write_text(yaml_content, encoding="utf-8")

    image_count = sum(
        1
        for path in images_dir.rglob("*")
        if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp")
    )

    with _train_lock:
        _train_state["dataset_dir"] = str(dataset_dir)
        _train_state["status"] = "idle"

    return {
        "status": "ok",
        "dataset_name": dataset_name,
        "image_count": image_count,
        "path": str(dataset_dir),
    }


def _load_classes_txt(dataset_dir: Path) -> list | None:
    """Load class names from classes.txt if it exists.
    Returns list of names, or None if not found.
    """
    for path in [dataset_dir / "classes.txt", dataset_dir / "labels" / "classes.txt"]:
        if path.exists():
            names = []
            with open(path, encoding="utf-8") as f:
                for line in f:
                    name = line.strip()
                    if name:
                        names.append(name)
            return names if names else None
    return None


def _detect_classes(dataset_dir: Path, labels_dir: Path) -> tuple[list, bool]:
    """Detect class names and whether remapping is needed.

    Returns (names, needs_remap):
      - names: list of class name strings indexed by class ID
      - needs_remap: True if label IDs don't start at 0 or have gaps

    Strategy:
      1. If classes.txt exists, use it as the authoritative source.
      2. Otherwise, derive from label file IDs.
      3. Detect if label IDs need remapping to 0-indexed.
    """
    # Try classes.txt first
    names_from_file = _load_classes_txt(dataset_dir)
    if names_from_file:
        names = names_from_file
    else:
        # Derive from label file IDs
        ids = set()
        if labels_dir.exists():
            for f in labels_dir.rglob("*.txt"):
                if f.name == "classes.txt":
                    continue
                with open(f, encoding="utf-8") as fh:
                    for line in fh:
                        parts = line.strip().split()
                        if parts:
                            try:
                                ids.add(int(parts[0]))
                            except ValueError:
                                pass
        names = [str(i) for i in sorted(ids)] if ids else ["0"]

    # Find the actual max class ID used in labels
    max_id = len(names) - 1
    if labels_dir.exists():
        for f in labels_dir.rglob("*.txt"):
            if f.name == "classes.txt":
                continue
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    parts = line.strip().split()
                    if parts:
                        try:
                            cid = int(parts[0])
                            if cid > max_id:
                                max_id = cid
                        except ValueError:
                            pass

    # Extend names list if label IDs exceed current names
    if max_id >= len(names):
        names = names + [str(i) for i in range(len(names), max_id + 1)]

    # Check if remapping is needed (IDs don't start at 0 or have gaps)
    ids_set = set()
    if labels_dir.exists():
        for f in labels_dir.rglob("*.txt"):
            if f.name == "classes.txt":
                continue
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    parts = line.strip().split()
                    if parts:
                        try:
                            ids_set.add(int(parts[0]))
                        except ValueError:
                            pass

    needs_remap = bool(ids_set) and (min(ids_set) != 0 or len(ids_set) != (max(ids_set) + 1))

    return names, needs_remap


def _detect_segmentation(labels_dir: Path) -> bool:
    """Detect if label files contain polygon segmentation data.
    Polygon lines have > 5 values (class + 3+ coordinate pairs).
    BBox lines have exactly 5 values (class + cx + cy + w + h).
    """
    if not labels_dir.exists():
        return False
    for f in labels_dir.rglob("*.txt"):
        if f.name == "classes.txt":
            continue
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                parts = line.strip().split()
                if len(parts) > 5:
                    return True
    return False


def _link_or_copy(source: str, destination: str) -> str:
    try:
        os.link(source, destination)
        return destination
    except OSError:
        return shutil.copy2(source, destination)


def _create_dataset_snapshot(dataset_dir: str | Path) -> Path:
    source = Path(dataset_dir).resolve()
    if not source.is_dir():
        raise FileNotFoundError("Dataset directory does not exist")
    snapshots = DATASETS_DIR / ".snapshots"
    snapshots.mkdir(parents=True, exist_ok=True)
    snapshot = snapshots / f"{source.name}-{uuid4().hex}"
    shutil.copytree(
        source,
        snapshot,
        copy_function=_link_or_copy,
    )
    return snapshot


def _run_training_with_snapshot(
    config: dict,
    snapshot_dir: str,
) -> None:
    try:
        _run_training(config, snapshot_dir)
    finally:
        shutil.rmtree(snapshot_dir, ignore_errors=True)


@router.post("/start")
async def start_training(config: TrainingStartRequest):
    """Start YOLO model training."""
    config = config.model_dump()
    try:
        resolved_model = resolve_training_model(
            config.get("model", "yolo26n.pt")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    config = dict(config)
    config["model"] = resolved_model

    with _train_lock:
        if (
            _train_state["status"] != "idle"
            or _train_state.get("_uploading", False)
        ):
            raise HTTPException(
                status_code=409,
                detail="Training runtime is not idle",
            )

        dataset_dir = _train_state.get("dataset_dir")
        if not dataset_dir or not Path(dataset_dir).exists():
            raise HTTPException(status_code=400, detail="No dataset uploaded")
        server_dataset_name = Path(dataset_dir).resolve().name
        if (
            config.get("dataset_name") is not None
            and config["dataset_name"] != server_dataset_name
        ):
            raise HTTPException(
                status_code=400,
                detail="dataset_name must match the uploaded dataset",
            )
        try:
            output_dir = resolve_training_output_dir(
                server_dataset_name,
                timestamp=int(time.time()),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        config["dataset_name"] = server_dataset_name
        config["output_dir"] = str(output_dir)

        # Reset state
        _train_state["status"] = "downloading"
        _train_state["current_epoch"] = 0
        _train_state["total_epochs"] = config.get("epochs", 50)
        _train_state["latest_metrics"] = None
        _train_state["logs"] = []
        _train_state["log_count"] = 0
        _train_state["result"] = None
        _train_state["_stop_flag"] = False
        _train_state["_last_progress_time"] = time.time()
        _train_state["_start_time"] = time.time()
        _train_state["_warnings"] = []
        try:
            snapshot_dir = _create_dataset_snapshot(dataset_dir)
        except Exception as exc:
            _train_state["status"] = "error"
            _train_state["_warnings"].append(
                f"Snapshot failed: {exc}"
            )
            raise HTTPException(
                status_code=500,
                detail=f"Could not create training snapshot: {exc}",
            ) from exc

    # Start training in background thread
    thread = threading.Thread(
        target=_run_training_with_snapshot,
        args=(config, str(snapshot_dir)),
        daemon=True,
    )
    _train_state["_thread"] = thread
    thread.start()

    return {"status": "started"}


def _get_device(requested_device: str) -> str:
    """Resolve training device with auto-detection and fallback.
    Returns a valid device string for ultralytics.
    """
    import torch

    if requested_device == "cpu":
        _log("Device: CPU (user selected)")
        return "cpu"

    # User requested GPU — check availability
    if not torch.cuda.is_available():
        _log("WARNING: CUDA not available, falling back to CPU")
        return "cpu"

    # Parse device index
    try:
        device_idx = int(requested_device)
    except (ValueError, TypeError):
        device_idx = 0

    gpu_count = torch.cuda.device_count()
    if device_idx >= gpu_count:
        _log(f"WARNING: GPU {device_idx} not found ({gpu_count} GPU(s)), using GPU 0")
        device_idx = 0

    gpu_name = torch.cuda.get_device_name(device_idx)
    gpu_mem = torch.cuda.get_device_properties(device_idx).total_memory // (1024**3)
    _log(f"Device: GPU {device_idx} — {gpu_name} ({gpu_mem} GB)")
    return str(device_idx)


def _remap_labels_if_needed(dataset_dir: Path, data_yaml: Path) -> Path:
    """Remap label class IDs to 0-indexed contiguous range if needed.

    YOLO requires class IDs to be 0, 1, ..., nc-1. If labels use non-contiguous
    or non-zero-starting IDs (e.g. 5,6,7,8,9), this creates a remapped copy.

    Returns the path to the (possibly remapped) label directory.
    """
    labels_dir = dataset_dir / "labels"
    if not labels_dir.exists():
        return labels_dir

    # Collect all class IDs
    all_ids = set()
    label_files = []
    for f in labels_dir.rglob("*.txt"):
        if f.name == "classes.txt":
            continue
        if f.is_file():
            label_files.append(f)
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    parts = line.strip().split()
                    if parts:
                        try:
                            all_ids.add(int(parts[0]))
                        except ValueError:
                            pass

    if not all_ids:
        return labels_dir

    sorted_ids = sorted(all_ids)
    # Check if already 0-indexed contiguous
    if sorted_ids[0] == 0 and len(sorted_ids) == sorted_ids[-1] + 1:
        return labels_dir  # No remapping needed

    # Build remapping: old_id -> new_id
    id_map = {old: new for new, old in enumerate(sorted_ids)}
    _log(f"Remapping class IDs: {id_map}")

    # Backup original labels, then replace in-place with remapped IDs
    backup_dir = dataset_dir / "_labels_backup"
    if backup_dir.exists():
        shutil.rmtree(backup_dir)
    shutil.copytree(labels_dir, backup_dir)
    _log(f"Backed up original labels to: {backup_dir}")

    remapped_count = 0
    for f in label_files:
        lines = []
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                parts = line.strip().split()
                if parts:
                    try:
                        old_id = int(parts[0])
                        parts[0] = str(id_map[old_id])
                        lines.append(" ".join(parts) + "\n")
                        remapped_count += 1
                    except (ValueError, KeyError):
                        lines.append(line)
                else:
                    lines.append(line)
        with open(f, "w", encoding="utf-8", newline="\n") as oh:
            oh.writelines(lines)

    _log(f"Remapped {remapped_count} label entries across {len(label_files)} files (in-place)")

    # Update data.yaml: fix nc and names to match new 0-indexed IDs
    if data_yaml.exists():
        import yaml
        with open(data_yaml, encoding="utf-8") as f:
            ydata = yaml.safe_load(f)
        ydata["nc"] = len(sorted_ids)

        # Get real class names: prefer classes.txt, fallback to data.yaml names
        real_names = _load_classes_txt(dataset_dir)
        orig_names = ydata.get("names", [])

        new_names = [""] * len(sorted_ids)
        for old_id, new_id in id_map.items():
            if real_names and old_id < len(real_names):
                # Use real name from classes.txt
                new_names[new_id] = real_names[old_id]
            elif isinstance(orig_names, list) and old_id < len(orig_names):
                new_names[new_id] = orig_names[old_id]
            else:
                new_names[new_id] = str(old_id)
        ydata["names"] = new_names
        ydata["path"] = str(dataset_dir)
        with open(data_yaml, "w", encoding="utf-8", newline="\n") as f:
            yaml.dump(ydata, f, default_flow_style=False, allow_unicode=True)
        _log(f"Updated data.yaml: nc={len(sorted_ids)}, names={ydata.get('names', [])}")

    return labels_dir


def _run_training(config: dict, dataset_dir: str):
    """Run YOLO training in background thread."""
    try:
        from ultralytics import YOLO

        model_name = config.get("model", "yolo26n.pt")
        epochs = config.get("epochs", 50)
        batch = config.get("batch", 16)
        imgsz = config.get("imgsz", 640)
        lr = config.get("lr", 0.01)
        dataset_name = config.get("dataset_name", "sop_dataset")

        # Resolve device with auto-detection
        device = _get_device(config.get("device", "cpu"))
        use_gpu = device != "cpu"

        # Auto-tune batch size for GPU: scale up for better utilization
        # but cap to avoid OOM on smaller GPUs
        if use_gpu:
            import torch
            gpu_mem_gb = torch.cuda.get_device_properties(int(device)).total_memory / (1024**3)
            if batch <= 16 and gpu_mem_gb >= 8:
                auto_batch = min(32, max(16, int(gpu_mem_gb * 2.5)))
                _log(f"Auto-tuning batch: {batch} → {auto_batch} (GPU has {gpu_mem_gb:.0f} GB)")
                batch = auto_batch

        # Try to download pre-trained model from China mirror first
        model_path = _download_pretrained(model_name)

        _log(f"Loading model: {model_name}")
        model = _load_yolo_model(model_path)

        _log(f"Dataset: {dataset_dir}")
        _log(f"Config: epochs={epochs}, batch={batch}, imgsz={imgsz}, lr={lr}, device={device}")

        # Count images for info
        images_dir = Path(dataset_dir) / "images"
        if images_dir.exists():
            img_count = sum(1 for _ in images_dir.rglob("*") if _.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp"))
            _log(f"Training images found: {img_count}")
            if img_count == 0:
                _log("WARNING: No images found in dataset — training will fail")

        data_yaml = Path(dataset_dir) / "data.yaml"
        if not data_yaml.exists():
            for sub in Path(dataset_dir).iterdir():
                if sub.is_dir() and (sub / "data.yaml").exists():
                    data_yaml = sub / "data.yaml"
                    break

        if not data_yaml.exists():
            raise FileNotFoundError(f"data.yaml not found in {dataset_dir}")

        # Remap label class IDs if they're not 0-indexed contiguous
        _remap_labels_if_needed(Path(dataset_dir), data_yaml)

        output_dir = Path(config["output_dir"]).resolve()
        if not output_dir.is_relative_to(MODELS_DIR.resolve()):
            raise ValueError("Training output path escapes the model directory")
        output_dir.mkdir(parents=True, exist_ok=True)

        with _train_lock:
            _train_state["status"] = "training"

        # Custom callback to capture metrics after each epoch
        epoch_start_time = [time.time()]

        def on_epoch_start(trainer):
            epoch_start_time[0] = time.time()

        def on_epoch_end(trainer):
            if _stop_requested():
                trainer.stop = True
                return
            epoch_elapsed = time.time() - epoch_start_time[0]
            metrics = trainer.validator.metrics
            with _train_lock:
                _train_state["current_epoch"] = trainer.epoch + 1
                _train_state["latest_metrics"] = {
                    "box_loss": float(trainer.loss_items[0]) if trainer.loss_items is not None else None,
                    "cls_loss": float(trainer.loss_items[1]) if trainer.loss_items is not None else None,
                    "dfl_loss": float(trainer.loss_items[2]) if trainer.loss_items is not None and len(trainer.loss_items) > 2 else None,
                    "map50": float(metrics.map50) if hasattr(metrics, "map50") else None,
                    "map50_95": float(metrics.map50_95) if hasattr(metrics, "map50_95") else None,
                }
            m = _train_state['latest_metrics']
            _log(f"Epoch {trainer.epoch + 1}/{epochs} ({epoch_elapsed:.0f}s): "
                 f"box_loss={m['box_loss']:.4f} cls_loss={m['cls_loss']:.4f} "
                 f"mAP50={m['map50']:.4f} mAP50-95={m['map50_95']:.4f}")

        model.add_callback("on_epoch_start", on_epoch_start)
        model.add_callback("on_epoch_end", on_epoch_end)

        _log("Starting training...")
        t0 = time.time()

        # Build training kwargs — enable workers and AMP for GPU
        train_kwargs = dict(
            data=str(data_yaml),
            epochs=epochs,
            batch=batch,
            imgsz=imgsz,
            lr0=lr,
            device=device,
            project=str(output_dir),
            name="train",
            exist_ok=True,
            verbose=False,
            # Performance settings
            workers=4 if use_gpu else 0,
            amp=use_gpu,          # Automatic Mixed Precision — faster on GPU
            cache="ram" if use_gpu else False,  # Cache images in RAM for faster loading
            patience=50,          # early stopping patience
        )

        results = model.train(**train_kwargs)

        elapsed = time.time() - t0

        if _stop_requested():
            _log("Training stopped by user")
            with _train_lock:
                _train_state["status"] = "stopped"
            return

        # Training completed — save results (with error handling for post-training steps)
        try:
            best_model = Path(results.save_dir) / "weights" / "best.pt"
            final_path = None
            if best_model.exists():
                final_path = MODELS_DIR / f"{dataset_name}_best.pt"
                try:
                    shutil.copy2(best_model, final_path)
                except OSError:
                    # copy2 can fail on NTFS/WSL2 — fallback to copy
                    shutil.copy(best_model, final_path)
                _log(f"Model saved: {final_path}")
            else:
                _log("WARNING: best.pt not found in training output")

            with _train_lock:
                _train_state["status"] = "completed"
                _train_state["model_path"] = str(final_path) if final_path else str(best_model)
                _train_state["result"] = {
                    "map50": float(results.results_dict.get("metrics/mAP50(B)", 0)),
                    "map50_95": float(results.results_dict.get("metrics/mAP50-95(B)", 0)),
                    "elapsed": round(elapsed, 1),
                    "model_path": str(final_path) if final_path else str(best_model),
                }

            _log(f"Training completed in {elapsed:.0f}s ({elapsed / max(epochs, 1):.1f}s/epoch)")
            _log(f"Final mAP50: {_train_state['result']['map50']:.4f}")

        except Exception as post_e:
            # Post-training save failed but training itself succeeded
            logger.exception("Post-training save failed")
            _log(f"Training finished but save failed: {post_e}")
            with _train_lock:
                _train_state["status"] = "completed"
                _train_state["_warnings"].append(f"Save warning: {post_e}")
                # Still report results even if copy failed
                _train_state["result"] = {
                    "map50": float(results.results_dict.get("metrics/mAP50(B)", 0)),
                    "map50_95": float(results.results_dict.get("metrics/mAP50-95(B)", 0)),
                    "elapsed": round(elapsed, 1),
                    "model_path": str(best_model) if best_model.exists() else None,
                }

    except Exception as e:
        import traceback as _tb
        logger.exception("Training failed")
        err_msg = str(e)
        tb_str = _tb.format_exc()
        with _train_lock:
            _train_state["status"] = "error"
            _train_state["_warnings"].append(f"Error: {err_msg}")
        _log(f"Training failed: {err_msg}")
        # Log full traceback for debugging
        for line in tb_str.strip().split('\n'):
            _log(f"  {line}")
        # Provide actionable hints for common errors
        if "CUDA out of memory" in err_msg:
            _log("HINT: Try reducing batch size or image size")
        elif "No labels found" in err_msg or "No images found" in err_msg:
            _log("HINT: Check dataset structure — need images/ and labels/ directories")
        elif "not enough memory" in err_msg.lower():
            _log("HINT: Close other applications or reduce batch size")
        elif "Permission denied" in err_msg:
            _log("HINT: Output directory is on /mnt/e/ (Windows NTFS) — check antivirus / file locking")


def _download_pretrained(model_name: str) -> str:
    """Load a pinned preset from cache or the official release."""
    resolved = resolve_training_model(model_name)
    if Path(resolved).is_absolute():
        return resolved
    model_name = resolved
    metadata = PRESET_TRAINING_MODELS.get(model_name)
    if not metadata or not metadata.get("sha256"):
        raise RuntimeError(
            f"Preset {model_name} has no pinned SHA-256"
        )
    expected_hash = str(metadata["sha256"]).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise RuntimeError(f"Preset {model_name} has an invalid SHA-256")
    model_path = BASE_DIR / "models" / model_name
    if model_path.exists():
        actual_hash = _sha256_file(model_path)
        if actual_hash != expected_hash:
            model_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"Preset {model_name} failed SHA-256 validation"
            )
        return str(model_path)

    model_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = model_path.with_suffix(model_path.suffix + ".tmp")
    try:
        _log(f"Downloading {model_name} from official release...")
        urllib.request.urlretrieve(
            str(metadata["url"]),
            str(temporary_path),
        )
        actual_hash = _sha256_file(temporary_path)
        if actual_hash != expected_hash:
            raise RuntimeError(
                f"Downloaded preset {model_name} failed SHA-256 validation"
            )
        temporary_path.replace(model_path)
        _log(f"Downloaded official preset: {model_name}")
        return str(model_path)
    except Exception as exc:
        temporary_path.unlink(missing_ok=True)
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(
            f"Failed to download pinned preset {model_name}: {exc}"
        ) from exc


def _load_yolo_model(model_path: str):
    """Single guarded entrypoint for training model deserialization."""
    path = Path(model_path)
    metadata = PRESET_TRAINING_MODELS.get(path.name)
    if metadata:
        expected_hash = str(metadata.get("sha256") or "").lower()
        actual_hash = _sha256_file(path)
        if actual_hash != expected_hash:
            raise RuntimeError(
                f"Preset {path.name} failed SHA-256 validation"
            )
    from ultralytics import YOLO

    return YOLO(str(path))


@router.get("/gpu-info")
async def get_gpu_info():
    """Get GPU availability and info for the training UI."""
    import torch
    info = {
        "cuda_available": torch.cuda.is_available(),
        "gpu_count": torch.cuda.device_count() if torch.cuda.is_available() else 0,
        "gpus": [],
    }
    if torch.cuda.is_available():
        for i in range(torch.cuda.device_count()):
            props = torch.cuda.get_device_properties(i)
            info["gpus"].append({
                "index": i,
                "name": props.name,
                "memory_gb": round(props.total_memory / (1024**3), 1),
                "compute_capability": f"{props.major}.{props.minor}",
            })
    return info


@router.get("/status")
async def get_training_status(offset: int = 0):
    """Get current training status and metrics.
    offset: return only log lines after this index (for deduplication).
    """
    import time as _time
    with _train_lock:
        all_logs = _train_state["logs"]
        total = len(all_logs)
        # Return only new lines since offset
        if offset < total:
            new_logs = all_logs[offset:]
        else:
            new_logs = []

        # Auto-detect stalls: if training and no progress for 120s
        warnings = list(_train_state["_warnings"])
        elapsed_total = None
        if _train_state["_start_time"]:
            elapsed_total = round(_time.time() - _train_state["_start_time"], 1)

        if _train_state["status"] == "training" and _train_state["_last_progress_time"]:
            idle_seconds = _time.time() - _train_state["_last_progress_time"]
            if idle_seconds > 120:
                stall_msg = f"No progress for {int(idle_seconds)}s — training may be stuck (check GPU memory / data loading)"
                if stall_msg not in warnings:
                    warnings.append(stall_msg)
            elif idle_seconds > 60:
                slow_msg = f"Slow progress — last update {int(idle_seconds)}s ago"
                if slow_msg not in warnings:
                    warnings.append(slow_msg)

        return {
            "status": _train_state["status"],
            "current_epoch": _train_state["current_epoch"],
            "total_epochs": _train_state["total_epochs"],
            "latest_metrics": _train_state["latest_metrics"],
            "logs": new_logs,
            "log_offset": offset,
            "log_total": total,
            "result": _train_state["result"],
            "warnings": warnings,
            "elapsed": elapsed_total,
        }


@router.post("/stop")
async def stop_training():
    """Stop ongoing training."""
    with _train_lock:
        _train_state["_stop_flag"] = True
    return {"status": "stopping"}


@router.get("/download")
async def download_model():
    """Download the trained model."""
    with _train_lock:
        path = _train_state.get("model_path")
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="No trained model available")
    return FileResponse(path, filename=Path(path).name)


@router.post("/use")
async def use_trained_model():
    """Set the trained model as the active detection model."""
    with _train_lock:
        path = _train_state.get("model_path")
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="No trained model available")

    if _model_manager is None:
        raise HTTPException(
            status_code=503,
            detail="Model manager not initialized",
        )
    try:
        return _model_manager.switch_model(path)
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
