"""Thread-safe in-process runtime metrics."""

from __future__ import annotations

import statistics
import threading
import time
from collections import deque


class MetricsRegistry:
    """Collect lightweight runtime metrics without external dependencies."""

    def __init__(self, max_latency_samples: int = 10000):
        self._started_at = time.monotonic()
        self._lock = threading.Lock()
        self._max_latency_samples = max_latency_samples
        self._cameras: dict[str, dict] = {}

    def _camera(self, camera_id: str) -> dict:
        camera_id = str(camera_id)
        if camera_id not in self._cameras:
            self._cameras[camera_id] = {
                "frames_captured": 0,
                "inference_count": 0,
                "reconnects": 0,
                "events_total": 0,
                "events_by_status": {},
                "latencies": deque(maxlen=self._max_latency_samples),
            }
        return self._cameras[camera_id]

    def record_frame(self, camera_id: str = "default") -> None:
        with self._lock:
            self._camera(camera_id)["frames_captured"] += 1

    def record_inference(
        self,
        camera_id: str,
        latency_ms: float,
    ) -> None:
        with self._lock:
            camera = self._camera(camera_id)
            camera["inference_count"] += 1
            camera["latencies"].append(max(0.0, float(latency_ms)))

    def record_reconnect(self, camera_id: str = "default") -> None:
        with self._lock:
            self._camera(camera_id)["reconnects"] += 1

    def record_event(
        self,
        camera_id: str,
        status: str,
    ) -> None:
        with self._lock:
            camera = self._camera(camera_id)
            camera["events_total"] += 1
            camera["events_by_status"][status] = (
                camera["events_by_status"].get(status, 0) + 1
            )

    def snapshot(self) -> dict:
        """Return a serializable copy of all metrics."""
        with self._lock:
            cameras = {
                camera_id: self._camera_snapshot(camera)
                for camera_id, camera in self._cameras.items()
            }

        return {
            "uptime_seconds": round(time.monotonic() - self._started_at, 3),
            "totals": {
                "frames_captured": sum(
                    camera["frames_captured"] for camera in cameras.values()
                ),
                "inference_count": sum(
                    camera["inference_count"] for camera in cameras.values()
                ),
                "reconnects": sum(
                    camera["reconnects"] for camera in cameras.values()
                ),
                "events_total": sum(
                    camera["events_total"] for camera in cameras.values()
                ),
            },
            "cameras": cameras,
        }

    @staticmethod
    def _camera_snapshot(camera: dict) -> dict:
        latencies = list(camera["latencies"])
        latency_summary = {
            "last": round(latencies[-1], 3) if latencies else 0.0,
            "avg": round(statistics.fmean(latencies), 3) if latencies else 0.0,
            "p50": round(_percentile(latencies, 0.50), 3) if latencies else 0.0,
            "p95": round(_percentile(latencies, 0.95), 3) if latencies else 0.0,
            "max": round(max(latencies), 3) if latencies else 0.0,
        }
        return {
            "frames_captured": camera["frames_captured"],
            "inference_count": camera["inference_count"],
            "reconnects": camera["reconnects"],
            "events_total": camera["events_total"],
            "events_by_status": dict(camera["events_by_status"]),
            "latency_ms": latency_summary,
        }


def _percentile(values: list[float], ratio: float) -> float:
    """Linear-interpolation percentile for a non-empty list."""
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * ratio
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


metrics = MetricsRegistry()
