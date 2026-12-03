"""Reproducible video inference benchmark."""

from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2


def benchmark_video(
    video_path: str | Path,
    detector,
    sample_fps: float = 2.0,
    max_frames: int = 500,
    preprocessor=None,
    runtime: dict | None = None,
) -> dict:
    """Run an object detector over sampled video frames.

    ``runtime`` records the backend/provider/device identity so reports from
    PyTorch, ONNX, and edge runtimes can be compared directly.
    """
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"Failed to open video: {video_path}")

    started = time.perf_counter()
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total_frames / fps if fps > 0 else 0.0
    sample_fps = max(float(sample_fps), 0.01)
    frame_interval = max(1, int(fps / sample_fps)) if fps > 0 else 1

    frame_index = 0
    sampled_frames = 0
    detections_total = 0
    latencies_ms = []

    try:
        while sampled_frames < max_frames:
            ok, frame = capture.read()
            if not ok:
                break

            if frame_index % frame_interval == 0:
                processed = (
                    preprocessor.process(frame)
                    if preprocessor is not None
                    else frame
                )
                result = detector.detect(processed)
                sampled_frames += 1
                detections_total += len(result.detections)
                latencies_ms.append(max(0.0, result.inference_time * 1000))

            frame_index += 1
    finally:
        capture.release()

    elapsed = max(time.perf_counter() - started, 0.001)
    return {
        "runtime": dict(runtime or {}),
        "video": {
            "path": str(video_path),
            "fps": round(fps, 3),
            "total_frames": total_frames,
            "duration_seconds": round(duration, 3),
            "sampled_frames": sampled_frames,
        },
        "throughput": {
            "processed_fps": round(sampled_frames / elapsed, 3),
            "wall_time_seconds": round(elapsed, 3),
        },
        "detections": {
            "total": detections_total,
            "avg_per_frame": (
                round(detections_total / sampled_frames, 3)
                if sampled_frames else 0.0
            ),
        },
        "latency_ms": _latency_summary(latencies_ms),
    }


def build_suite_report(
    manifest: dict,
    runs: list[dict],
    generated_at: datetime | None = None,
) -> dict:
    """Wrap per-run benchmark reports in a publishable suite report."""
    moment = generated_at or datetime.now(timezone.utc)
    return {
        "suite": manifest.get("name", "suite"),
        "hardware": manifest.get("hardware", ""),
        "model_card": dict(manifest.get("model_card") or {}),
        "generated_at": moment.isoformat(),
        "runs": list(runs),
    }


def _latency_summary(values: list[float]) -> dict:
    if not values:
        return {"avg": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0}
    return {
        "avg": round(statistics.fmean(values), 3),
        "p50": round(_percentile(values, 0.50), 3),
        "p95": round(_percentile(values, 0.95), 3),
        "max": round(max(values), 3),
    }


def _percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * ratio
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction

