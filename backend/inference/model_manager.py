"""Atomic switching of all live detector backends."""

from __future__ import annotations

import threading
from pathlib import Path


class ModelManager:
    """Own live inference engines and atomically replace their detectors."""

    def __init__(self, detector_factory):
        self._detector_factory = detector_factory
        self._engines = []
        self._current_detector = None
        self._lock = threading.RLock()

    def set_current_detector(self, detector) -> None:
        with self._lock:
            self._current_detector = detector

    def get_current_detector(self):
        with self._lock:
            return self._current_detector

    def register_engine(self, engine) -> None:
        with self._lock:
            if engine not in self._engines:
                self._engines.append(engine)

    def switch_model(self, model_path: str) -> dict:
        path = Path(model_path).expanduser().resolve()
        if not path.is_file():
            raise ValueError("model file does not exist")

        with self._lock:
            engines = list(self._engines)
            if not engines:
                raise ValueError("No live inference engines are registered")

            candidates = []
            for _engine in engines:
                candidate = self._detector_factory()
                candidate.load_model(str(path))
                if (
                    getattr(candidate, "is_mock", True)
                    or getattr(candidate, "degradation_reason", None)
                ):
                    raise RuntimeError(
                        "Candidate model did not load in strict mode"
                    )
                candidates.append(candidate)

            gates = [
                engine.detection_gate
                for engine in engines
            ]
            for gate in sorted(gates, key=id):
                gate.acquire()
            previous = []
            try:
                previous = [engine.detector for engine in engines]
                for engine, candidate in zip(engines, candidates):
                    engine.detector = candidate
                self._current_detector = candidates[0]
            except Exception:
                for engine, old_detector in zip(engines, previous):
                    engine.detector = old_detector
                raise
            finally:
                for gate in reversed(sorted(gates, key=id)):
                    gate.release()

        return {
            "status": "ok",
            "model_path": str(path),
            "detector_count": len(candidates),
            "previous_paths": [
                str(getattr(detector, "model_path", ""))
                for detector in previous
            ],
        }
