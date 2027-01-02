"""Build labeled LSTM feature sequences from a recorded training session."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np


def build_feature_dataset(
    frames: Iterable,
    analyzed_steps: list[dict],
    *,
    timesteps: int = 16,
    stride: int | None = None,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Slice recorded frame features into fixed-length labeled windows.

    Each analyzed step's time range defines a class. Frames without fused
    features are ignored, and short segments are padded by edge repetition.
    """
    frames = list(frames)
    if timesteps < 1:
        raise ValueError("timesteps must be >= 1")
    stride = max(1, int(stride or max(1, timesteps // 2)))
    if not analyzed_steps:
        raise ValueError("No analyzed steps available; run analysis first")

    ordered_steps = sorted(
        analyzed_steps,
        key=lambda item: int(item.get("order", 0)),
    )
    class_names = [
        str(step.get("name") or step.get("step_id"))
        for step in ordered_steps
    ]
    windows: list[np.ndarray] = []
    labels: list[int] = []

    for class_index, step in enumerate(ordered_steps):
        start = step.get("_start_time", step.get("start_time"))
        end = step.get("_end_time", step.get("end_time"))
        if start is None or end is None:
            continue
        # Allow tiny floating-point/clock skew on boundaries.
        segment = [
            frame.features
            for frame in frames
            if frame.features is not None
            and float(start) - 1e-6 <= frame.timestamp <= float(end) + 1e-6
        ]
        if not segment:
            continue
        dim = len(segment[0])
        if any(len(vector) != dim for vector in segment):
            raise ValueError(
                "Recorded feature vectors have inconsistent dimensions"
            )
        if len(segment) < timesteps:
            pad_front = (timesteps - len(segment)) // 2
            pad_back = timesteps - len(segment) - pad_front
            segment = (
                [segment[0]] * pad_front
                + segment
                + [segment[-1]] * pad_back
            )
        last_start = len(segment) - timesteps
        starts = list(range(0, last_start + 1, stride))
        if starts[-1] != last_start:
            starts.append(last_start)
        for window_start in starts:
            windows.append(
                np.asarray(
                    segment[window_start:window_start + timesteps],
                    dtype=np.float32,
                )
            )
            labels.append(class_index)

    if not windows:
        raise ValueError(
            "No labeled feature windows could be built; check that the "
            "session was recorded with fused features and analysis completed"
        )
    return (
        np.stack(windows),
        np.asarray(labels, dtype=np.int64),
        class_names,
    )


def dataset_summary(X: np.ndarray, y: np.ndarray, class_names: list[str]) -> dict:
    return {
        "samples": int(X.shape[0]),
        "timesteps": int(X.shape[1]),
        "feature_size": int(X.shape[2]),
        "class_names": class_names,
        "class_counts": {
            name: int((y == index).sum())
            for index, name in enumerate(class_names)
        },
    }
