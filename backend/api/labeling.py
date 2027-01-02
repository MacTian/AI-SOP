"""YOLO data labeling API: auto-label images using YOLO detection."""

import io
import logging
import zipfile
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from backend.api.auth import enforce_access
from backend.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/label", tags=["Labeling"], dependencies=[Depends(enforce_access)])

# Will be set by main.py
_detector = None
_detector_provider = None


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


def _decode_upload(content: bytes):
    nparr = np.frombuffer(content, np.uint8)
    return cv2.imdecode(nparr, cv2.IMREAD_COLOR)


def _detect_image(img):
    detector = _current_detector()
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    return detector.detect(img)


def _serialize_auto_detections(img, det_result) -> dict:
    h, w = img.shape[:2]
    detections = []
    for det in det_result.detections:
        x1, y1, x2, y2 = det.bbox
        detections.append({
            "cls": det.class_name,
            "conf": det.confidence,
            "type": "box",
            "x": ((x1 + x2) / 2) / w,
            "y": ((y1 + y2) / 2) / h,
            "w": (x2 - x1) / w,
            "h": (y2 - y1) / h,
            "x1": x1, "y1": y1, "x2": x2, "y2": y2,
            "img_w": w, "img_h": h,
        })
    return {
        "detections": detections,
        "image_size": {"width": w, "height": h},
    }


def _process_batch_item(filename, content):
    img = _decode_upload(content)
    if img is None:
        return {"filename": filename, "error": "Invalid image"}
    det_result = _detect_image(img)
    h, w = img.shape[:2]
    return {
        "filename": filename,
        "detections": [
            {
                "cls": d.class_name,
                "conf": d.confidence,
                "type": "box",
                "x": ((d.bbox[0] + d.bbox[2]) / 2) / w,
                "y": ((d.bbox[1] + d.bbox[3]) / 2) / h,
                "w": (d.bbox[2] - d.bbox[0]) / w,
                "h": (d.bbox[3] - d.bbox[1]) / h,
            }
            for d in det_result.detections
        ],
    }


def _check_image_size(content: bytes) -> None:
    max_bytes = max(1, int(settings.labeling_max_image_bytes))
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds the maximum size of {max_bytes} bytes",
        )


@router.post("/auto")
async def auto_label(file: UploadFile = File(...)):
    """Upload an image and return YOLO auto-detection results as labeling suggestions."""
    if _detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")

    content = await file.read()
    _check_image_size(content)
    img = await run_in_threadpool(_decode_upload, content)
    if img is None:
        raise HTTPException(status_code=400, detail="Invalid image file")

    det_result = await run_in_threadpool(_detect_image, img)
    return await run_in_threadpool(_serialize_auto_detections, img, det_result)


@router.post("/batch")
async def batch_label(files: list[UploadFile] = File(...)):
    """Batch auto-label multiple images."""
    if _detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    max_files = max(1, int(settings.labeling_max_batch_files))
    if len(files) > max_files:
        raise HTTPException(
            status_code=413,
            detail=f"Batch exceeds the maximum of {max_files} files",
        )

    results = []
    for file in files:
        content = await file.read()
        _check_image_size(content)
        results.append(
            await run_in_threadpool(
                _process_batch_item,
                file.filename,
                content,
            )
        )

    return {"results": results}
