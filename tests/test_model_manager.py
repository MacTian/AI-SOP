"""Atomic live model switching across all inference engines."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest


class FakeDetector:
    def __init__(self, model_path=None, fail=False):
        self.model_path = model_path
        self.fail = fail
        self.is_mock = model_path is None

    def load_model(self, model_path=None):
        if self.fail:
            raise RuntimeError("candidate load failed")
        self.model_path = str(model_path)
        self.is_mock = False


class FakeEngine:
    def __init__(self, detector):
        self.detector = detector
        self.detection_gate = threading.RLock()

    def detect(self):
        with self.detection_gate:
            return self.detector


def _model(tmp_path):
    path = tmp_path / "candidate.pt"
    path.write_bytes(b"fake")
    return path


def test_model_manager_switches_every_registered_engine(tmp_path):
    from backend.inference.model_manager import ModelManager

    old_engines = [
        FakeEngine(FakeDetector("/old/camera-0.pt")),
        FakeEngine(FakeDetector("/old/camera-1.pt")),
    ]
    factory_calls = []

    def factory():
        detector = FakeDetector()
        factory_calls.append(detector)
        return detector

    manager = ModelManager(detector_factory=factory)
    for engine in old_engines:
        manager.register_engine(engine)

    result = manager.switch_model(_model(tmp_path))

    assert len(factory_calls) == 2
    assert result["detector_count"] == 2
    assert [engine.detector for engine in old_engines] == factory_calls
    assert all(
        engine.detector.model_path == str(_model(tmp_path))
        for engine in old_engines
    )


def test_candidate_failure_keeps_old_detectors(tmp_path):
    from backend.inference.model_manager import ModelManager

    old = FakeDetector("/old/camera.pt")
    engine = FakeEngine(old)

    def factory():
        return FakeDetector(fail=True)

    manager = ModelManager(detector_factory=factory)
    manager.register_engine(engine)

    with pytest.raises(RuntimeError, match="candidate"):
        manager.switch_model(_model(tmp_path))

    assert engine.detector is old


def test_switch_waits_for_inflight_detection_and_blocks_new_detects(
    tmp_path,
):
    from backend.inference.model_manager import ModelManager

    old = FakeDetector("/old/camera.pt")
    engine = FakeEngine(old)
    manager = ModelManager(detector_factory=lambda: FakeDetector())
    manager.register_engine(engine)

    detect_entered = threading.Event()
    release_detect = threading.Event()
    switch_finished = threading.Event()
    observed = []

    def detection():
        with engine.detection_gate:
            detect_entered.set()
            release_detect.wait(timeout=2)
            observed.append(engine.detector)

    def switch():
        manager.switch_model(_model(tmp_path))
        switch_finished.set()

    detect_thread = threading.Thread(target=detection)
    detect_thread.start()
    assert detect_entered.wait(timeout=1)

    switch_thread = threading.Thread(target=switch)
    switch_thread.start()
    time.sleep(0.05)
    assert switch_finished.is_set() is False

    release_detect.set()
    detect_thread.join(timeout=1)
    switch_thread.join(timeout=1)

    assert observed == [old]
    assert engine.detector is not old
    assert engine.detector.model_path == str(_model(tmp_path))


def test_invalid_or_missing_model_is_rejected_before_factory(tmp_path):
    from backend.inference.model_manager import ModelManager

    calls = []
    manager = ModelManager(
        detector_factory=lambda: calls.append(True) or FakeDetector()
    )

    with pytest.raises(ValueError, match="model"):
        manager.switch_model(tmp_path / "missing.pt")

    assert calls == []
