"""Training API: start/stop training, get results, save SOP."""

from functools import partial
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from backend.api.auth import enforce_access
from backend.config import settings
from backend.training.dataset import build_feature_dataset, dataset_summary

router = APIRouter(prefix="/api/training", tags=["Training"], dependencies=[Depends(enforce_access)])

# Will be set by main.py
_session = None
_analyzer = None
_sop_manager = None
_lstm_trainer = None
_on_sop_change_callback = None


def set_session(session):
    global _session
    _session = session


def set_analyzer(analyzer):
    global _analyzer
    _analyzer = analyzer


def set_sop_manager(manager):
    global _sop_manager
    _sop_manager = manager


def set_lstm_trainer(trainer):
    global _lstm_trainer
    _lstm_trainer = trainer


def set_on_sop_change_callback(callback):
    global _on_sop_change_callback
    _on_sop_change_callback = callback


class TrainingStartRequest(BaseModel):
    sop_name: str = "New SOP"
    sop_description: str = ""


class StepUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    expected_objects: list[str] | None = None
    min_confidence: float | None = None
    timeout: int | None = None
    order: int | None = None


class SaveSopRequest(BaseModel):
    sop_id: str
    name: str
    version: str = "1.0"
    description: str = ""


# Store analyzed steps temporarily
_analyzed_steps: list[dict] = []


@router.post("/start")
async def start_training(req: TrainingStartRequest):
    """Start a new training session (begin recording)."""
    if _session is None:
        raise HTTPException(status_code=503, detail="Training not initialized")

    ok = _session.start(sop_name=req.sop_name, sop_description=req.sop_description)
    if not ok:
        raise HTTPException(status_code=409, detail="Training already in progress")

    return {"status": "recording", "message": "Training started"}


@router.post("/stop")
async def stop_training():
    """Stop recording and analyze captured frames."""
    global _analyzed_steps

    if _session is None:
        raise HTTPException(status_code=503, detail="Training not initialized")

    ok = _session.stop()
    if not ok:
        raise HTTPException(status_code=409, detail="No training in progress")

    # Analyze frames
    frames = _session.get_frames()
    if not frames:
        _session.reset()
        raise HTTPException(status_code=400, detail="No frames recorded")

    _analyzed_steps = _analyzer.analyze(frames)

    # Update session state
    _session._state.status = "ready"

    return {
        "status": "ready",
        "steps_found": len(_analyzed_steps),
        "frame_count": len(frames),
        "duration": round(_session._state.duration, 1),
    }


@router.get("/status")
async def get_status():
    """Get current training session status."""
    if _session is None:
        return {"status": "idle"}
    return _session.get_state_dict()


@router.get("/result")
async def get_result():
    """Get analysis result (identified steps)."""
    if not _analyzed_steps:
        raise HTTPException(
            status_code=404,
            detail="No analysis result available. Run training first.",
        )

    # Return steps without internal fields
    clean_steps = []
    for step in _analyzed_steps:
        clean = {k: v for k, v in step.items() if not k.startswith("_")}
        clean_steps.append(clean)

    return {
        "steps": clean_steps,
        "total_steps": len(clean_steps),
    }


@router.put("/step/{step_id}")
async def update_step(step_id: str, req: StepUpdateRequest):
    """Update a step in the analysis result (manual adjustment)."""
    global _analyzed_steps

    for step in _analyzed_steps:
        if step["step_id"] == step_id:
            if req.name is not None:
                step["name"] = req.name
            if req.description is not None:
                step["description"] = req.description
            if req.expected_objects is not None:
                step["expected_objects"] = req.expected_objects
            if req.min_confidence is not None:
                step["min_confidence"] = req.min_confidence
            if req.timeout is not None:
                step["timeout"] = req.timeout
            if req.order is not None:
                step["order"] = req.order
            return {"status": "updated", "step": {k: v for k, v in step.items() if not k.startswith("_")}}

    raise HTTPException(status_code=404, detail=f"Step '{step_id}' not found")


@router.delete("/step/{step_id}")
async def delete_step(step_id: str):
    """Delete a step from the analysis result."""
    global _analyzed_steps
    before = len(_analyzed_steps)
    _analyzed_steps = [s for s in _analyzed_steps if s["step_id"] != step_id]
    if len(_analyzed_steps) == before:
        raise HTTPException(status_code=404, detail=f"Step '{step_id}' not found")

    # Re-number
    for i, step in enumerate(_analyzed_steps):
        step["step_id"] = f"auto_step_{i + 1}"
        step["order"] = i

    return {"status": "deleted", "remaining": len(_analyzed_steps)}


@router.post("/step/reorder")
async def reorder_steps(step_ids: list[str]):
    """Reorder steps by providing step_ids in desired order."""
    global _analyzed_steps

    original = list(_analyzed_steps)
    id_map = {s["step_id"]: s for s in original}
    if len(step_ids) != len(set(step_ids)):
        raise HTTPException(status_code=400, detail="Duplicate step_id in reorder")
    unknown = [sid for sid in step_ids if sid not in id_map]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown step_id in reorder: {unknown[0]}",
        )

    requested = set(step_ids)
    ordered_originals = [id_map[sid] for sid in step_ids]
    ordered_originals.extend(
        step for step in original if step["step_id"] not in requested
    )
    reordered = []
    for i, old_step in enumerate(ordered_originals):
        step = dict(old_step)
        step["order"] = i
        step["step_id"] = f"auto_step_{i + 1}"
        reordered.append(step)

    _analyzed_steps = reordered
    return {"status": "reordered", "steps": len(_analyzed_steps)}


@router.post("/save")
async def save_as_sop(req: SaveSopRequest):
    """Save the analyzed steps as a formal SOP definition."""
    global _analyzed_steps

    if not _analyzed_steps:
        raise HTTPException(status_code=400, detail="No steps to save")

    if _sop_manager is None:
        raise HTTPException(status_code=503, detail="SOP manager not initialized")

    from backend.sop.schema import SopDefinition, SopStep, StepRule

    steps = []
    for s in _analyzed_steps:
        step = SopStep(
            step_id=s["step_id"],
            name=s["name"],
            description=s.get("description", ""),
            order=s.get("order", 0),
            estimated_duration=s.get("estimated_duration", 30),
            timeout=s.get("timeout", 120),
            rule=StepRule(
                expected_objects=s.get("expected_objects", []),
                min_confidence=s.get("min_confidence", 0.5),
                required_count=s.get("required_count", 1),
            ),
        )
        steps.append(step)

    sop = SopDefinition(
        sop_id=req.sop_id,
        name=req.name,
        version=req.version,
        description=req.description,
        steps=steps,
    )
    _sop_manager.save(sop)
    if _on_sop_change_callback is not None:
        _on_sop_change_callback()

    # Reset training session
    if _session:
        _session.reset()
    _analyzed_steps = []

    return {"status": "saved", "sop_id": req.sop_id, "step_count": len(steps)}


@router.post("/reset")
async def reset_training():
    """Reset training session."""
    global _analyzed_steps
    if _session:
        _session.reset()
    _analyzed_steps = []
    return {"status": "reset"}


class LstmTrainRequest(BaseModel):
    num_classes: int = 5
    epochs: int = 30
    hidden_size: int = 128
    class_names: list[str] | None = None


@router.post("/lstm/train")
async def train_lstm(req: LstmTrainRequest):
    """Train LSTM step classifier on synthetic data."""
    if _lstm_trainer is None:
        raise HTTPException(status_code=503, detail="LSTM trainer not initialized")

    if _lstm_trainer.is_training:
        raise HTTPException(status_code=409, detail="Training already in progress")

    # Update trainer params
    _lstm_trainer.num_classes = req.num_classes
    _lstm_trainer.epochs = req.epochs
    _lstm_trainer.hidden_size = req.hidden_size
    if req.class_names:
        if len(req.class_names) != req.num_classes:
            raise HTTPException(
                status_code=400,
                detail="class_names length must match num_classes",
            )
        _lstm_trainer.class_names = req.class_names
    else:
        _lstm_trainer.class_names = [
            f"step_{index}"
            for index in range(req.num_classes)
        ]

    # Run CPU/GPU training off the event loop so live APIs stay responsive.
    result = await run_in_threadpool(_lstm_trainer.train)
    return result


@router.post("/lstm/train-dataset")
async def train_lstm_dataset(
    file: UploadFile = File(...),
    num_classes: int = Form(5),
    epochs: int = Form(30),
    hidden_size: int = Form(128),
    validation_split: float = Form(0.2),
    class_names: str | None = Form(None),
):
    """Train the LSTM on recorded feature sequences from an .npz dataset."""
    if _lstm_trainer is None:
        raise HTTPException(status_code=503, detail="LSTM trainer not initialized")
    if _lstm_trainer.is_training:
        raise HTTPException(status_code=409, detail="Training already in progress")
    if not 2 <= num_classes <= 100:
        raise HTTPException(status_code=400, detail="num_classes must be 2..100")
    if not 1 <= epochs <= 500:
        raise HTTPException(status_code=400, detail="epochs must be 1..500")
    if not 8 <= hidden_size <= 1024:
        raise HTTPException(status_code=400, detail="hidden_size must be 8..1024")
    if not 0.0 <= validation_split < 1.0:
        raise HTTPException(
            status_code=400,
            detail="validation_split must be in [0, 1)",
        )

    names = None
    if class_names:
        names = [
            item.strip()
            for item in class_names.split(",")
            if item.strip()
        ]
        if len(names) != num_classes:
            raise HTTPException(
                status_code=400,
                detail="class_names count must match num_classes",
            )

    max_bytes = max(1, int(settings.lstm_dataset_max_bytes))
    content = bytearray()
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        content.extend(chunk)
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Dataset exceeds the maximum size of {max_bytes} bytes",
            )
    if not content:
        raise HTTPException(status_code=400, detail="Empty dataset file")

    try:
        import numpy as np

        with np.load(io.BytesIO(bytes(content)), allow_pickle=False) as archive:
            if "X" not in archive or "y" not in archive:
                raise ValueError("NPZ must contain X and y arrays")
            X = np.array(archive["X"], dtype=np.float32)
            y = np.array(archive["y"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid NPZ dataset: {exc}")

    from backend.inference.lstm_trainer import validate_training_arrays

    try:
        validate_training_arrays(
            X,
            y,
            num_classes=num_classes,
            input_size=_lstm_trainer.input_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    _lstm_trainer.num_classes = num_classes
    _lstm_trainer.epochs = epochs
    _lstm_trainer.hidden_size = hidden_size
    if names:
        _lstm_trainer.class_names = names
    else:
        _lstm_trainer.class_names = [
            f"step_{index}" for index in range(num_classes)
        ]

    return await run_in_threadpool(
        partial(
            _lstm_trainer.train_from_arrays,
            X,
            y,
            validation_split=validation_split,
            class_names=_lstm_trainer.class_names,
        )
    )


def _session_dataset(timesteps: int, stride: int | None):
    if _session is None:
        raise HTTPException(status_code=503, detail="Training session not initialized")
    frames = _session.get_frames()
    if not frames:
        raise HTTPException(
            status_code=400,
            detail="No recorded frames; record and analyze a session first",
        )
    try:
        X, y, class_names = build_feature_dataset(
            frames,
            _analyzed_steps,
            timesteps=timesteps,
            stride=stride,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if len(set(y.tolist())) < 2:
        raise HTTPException(
            status_code=400,
            detail="Recorded session must contain at least two analyzed steps",
        )
    return X, y, class_names


@router.get("/lstm/session-dataset")
async def export_lstm_session_dataset(
    timesteps: int = 16,
    stride: int | None = None,
):
    """Export the current recorded session as a labeled .npz dataset."""
    if not 2 <= timesteps <= 512:
        raise HTTPException(status_code=400, detail="timesteps must be 2..512")
    X, y, class_names = _session_dataset(timesteps, stride)
    import numpy as np

    buffer = io.BytesIO()
    np.savez_compressed(
        buffer,
        X=X,
        y=y,
        class_names=np.asarray(class_names, dtype=object),
    )
    summary = dataset_summary(X, y, class_names)
    from fastapi.responses import Response

    return Response(
        content=buffer.getvalue(),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="lstm_dataset.npz"',
            "X-Dataset-Samples": str(summary["samples"]),
            "X-Dataset-Classes": str(len(class_names)),
        },
    )


@router.post("/lstm/train-session")
async def train_lstm_on_session(
    timesteps: int = Form(16),
    stride: int | None = Form(None),
    epochs: int = Form(30),
    hidden_size: int = Form(128),
    validation_split: float = Form(0.2),
):
    """Build a dataset from the recorded session and train the LSTM on it."""
    if _lstm_trainer is None:
        raise HTTPException(status_code=503, detail="LSTM trainer not initialized")
    if _lstm_trainer.is_training:
        raise HTTPException(status_code=409, detail="Training already in progress")
    if not 2 <= timesteps <= 512:
        raise HTTPException(status_code=400, detail="timesteps must be 2..512")
    if not 1 <= epochs <= 500:
        raise HTTPException(status_code=400, detail="epochs must be 1..500")
    if not 8 <= hidden_size <= 1024:
        raise HTTPException(status_code=400, detail="hidden_size must be 8..1024")
    if not 0.0 <= validation_split < 1.0:
        raise HTTPException(
            status_code=400,
            detail="validation_split must be in [0, 1)",
        )
    X, y, class_names = _session_dataset(timesteps, stride)
    _lstm_trainer.num_classes = len(class_names)
    _lstm_trainer.epochs = epochs
    _lstm_trainer.hidden_size = hidden_size
    _lstm_trainer.class_names = class_names
    result = await run_in_threadpool(
        partial(
            _lstm_trainer.train_from_arrays,
            X,
            y,
            validation_split=validation_split,
            class_names=class_names,
        )
    )
    result["dataset"] = dataset_summary(X, y, class_names)
    return result


@router.get("/lstm/status")
async def lstm_status():
    """Get LSTM training status."""
    if _lstm_trainer is None:
        return {"status": "not_initialized"}
    return _lstm_trainer.get_status()
