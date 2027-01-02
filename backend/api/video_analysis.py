"""Video file analysis: upload a video and run SOP detection on its frames."""

import asyncio
import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from starlette.concurrency import run_in_threadpool

from backend.api.auth import enforce_access
from backend.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/video", tags=["Video Analysis"], dependencies=[Depends(enforce_access)])

# Will be set by main.py
_detector = None
_detector_provider = None
_preprocessor = None
_rule_engine = None
_sop_manager = None


def set_detector(detector):
    global _detector
    _detector = detector


def set_detector_provider(provider):
    global _detector_provider
    _detector_provider = provider


def _current_detector():
    if _detector_provider is not None:
        detector = _detector_provider()
        if detector is not None:
            return detector
    return _detector


def set_preprocessor(preprocessor):
    global _preprocessor
    _preprocessor = preprocessor


def set_rule_engine(rule_engine):
    global _rule_engine
    _rule_engine = rule_engine


def set_sop_manager(sop_manager):
    global _sop_manager
    _sop_manager = sop_manager


async def _save_upload_limited(file: UploadFile, tmp_path: Path) -> int:
    """Stream an upload to disk while enforcing the configured size cap."""
    max_bytes = max(1, int(settings.video_analysis_max_bytes))
    written = 0
    try:
        with open(tmp_path, "wb") as handle:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "Video exceeds the maximum upload size of "
                            f"{max_bytes} bytes"
                        ),
                    )
                handle.write(chunk)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return written


def _analyze_video_file(
    tmp_path: str,
    filename: str | None,
    sop_id: str | None,
    sample_fps: float,
    max_frames: int,
) -> dict:
    """Run blocking OpenCV/detector work outside the event loop."""
    import cv2

    rule_engine = _rule_engine
    sop_manager = _sop_manager
    preprocessor = _preprocessor
    detector = _current_detector()
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")

    # Determine which SOPs to check
    sop_ids = []
    if sop_id:
        sop_ids = [sop_id]
    elif sop_manager:
        sop_ids = [s["sop_id"] for s in sop_manager.list_sops()]

    # Load rules for target SOPs
    step_rules_map = {}
    if rule_engine and sop_manager:
        for sid in sop_ids:
            try:
                sop = sop_manager.load(sid)
                step_rules_map[sid] = [
                    {
                        "step_id": step.step_id,
                        "step_name": step.name,
                        "expected_objects": step.rule.expected_objects,
                        "min_confidence": step.rule.min_confidence,
                        "required_count": step.rule.required_count,
                    }
                    for step in sop.steps
                ]
            except Exception:
                pass

    cap = cv2.VideoCapture(tmp_path)
    try:
        if not cap.isOpened():
            raise HTTPException(
                status_code=400,
                detail="Failed to open video file",
            )

        video_fps = cap.get(cv2.CAP_PROP_FPS) or 30
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / video_fps if video_fps > 0 else 0
        frame_interval = max(1, int(video_fps / sample_fps))

        detections_log = []
        frame_idx = 0
        processed_count = 0

        while cap.isOpened() and processed_count < max_frames:
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx % frame_interval == 0:
                processed = preprocessor.process(frame) if preprocessor else frame
                result = detector.detect(processed)

                frame_detections = []
                for sid, rules in step_rules_map.items():
                    for rule in rules:
                        expected = set(rule["expected_objects"])
                        min_conf = rule["min_confidence"]
                        required = rule["required_count"]

                        matching = [
                            d for d in result.detections
                            if d.class_name in expected
                            and d.confidence >= min_conf
                        ]

                        if len(matching) >= required:
                            frame_detections.append({
                                "sop_id": sid,
                                "step_id": rule["step_id"],
                                "step_name": rule["step_name"],
                                "matched_objects": [
                                    d.class_name for d in matching
                                ],
                                "avg_confidence": round(
                                    sum(d.confidence for d in matching)
                                    / len(matching),
                                    3,
                                ),
                            })

                if frame_detections:
                    timestamp = frame_idx / video_fps if video_fps > 0 else 0
                    detections_log.append({
                        "frame": frame_idx,
                        "timestamp": round(timestamp, 2),
                        "detections": frame_detections,
                    })

                processed_count += 1

            frame_idx += 1
    finally:
        cap.release()

    return {
        "video_info": {
            "filename": filename,
            "duration": round(duration, 2),
            "fps": video_fps,
            "total_frames": total_frames,
            "sampled_frames": processed_count,
        },
        "sops_checked": sop_ids,
        "matching_events": len(detections_log),
        "timeline": detections_log,
    }


@router.post("/analyze")
async def analyze_video(
    file: UploadFile = File(...),
    sop_id: str | None = None,
    sample_fps: float = 2.0,
    max_frames: int = 500,
):
    """Upload a video file and analyze it against SOP rules.

    Blocking decoding/inference runs in a worker thread so live monitoring and
    WebSocket traffic stay responsive.
    """
    if _detector is None and _detector_provider is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    if sample_fps <= 0 or sample_fps > 60:
        raise HTTPException(
            status_code=400,
            detail="sample_fps must be between 0 and 60",
        )
    if max_frames < 1 or max_frames > 10000:
        raise HTTPException(
            status_code=400,
            detail="max_frames must be between 1 and 10000",
        )

    suffix = Path(file.filename).suffix if file.filename else ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        await _save_upload_limited(file, tmp_path)
        return await run_in_threadpool(
            _analyze_video_file,
            str(tmp_path),
            file.filename,
            sop_id,
            sample_fps,
            max_frames,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
