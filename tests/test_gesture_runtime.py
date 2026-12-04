"""Per-camera gesture state and MediaPipe serialization regressions."""

from __future__ import annotations

import threading
import time

import numpy as np

from backend.inference.gesture_classifier import GestureClassifier
from backend.inference.hand_extractor import TOTAL_HAND_FEATURE_SIZE


def _hand_features(wrist_y: float) -> np.ndarray:
    landmarks = np.zeros((21, 3), dtype=np.float32)
    landmarks[:, 0] = np.linspace(0.2, 0.6, 21)
    landmarks[:, 1] = wrist_y + np.linspace(-0.02, 0.02, 21)
    return landmarks.reshape(-1)


def test_gesture_history_is_keyed_by_camera_and_hand():
    classifier = GestureClassifier(history_size=8, velocity_threshold=0.001)
    combined = np.concatenate([
        _hand_features(0.1),
        np.zeros(63, dtype=np.float32),
    ])

    classifier.classify_both_hands(combined, camera_id="camera-0")
    classifier.classify_both_hands(combined, camera_id="camera-1")

    assert set(classifier._history) == {
        ("camera-0", 0),
        ("camera-1", 0),
    }
    assert len(classifier._history[("camera-0", 0)]) == 1
    assert len(classifier._history[("camera-1", 0)]) == 1


def test_gesture_camera_pruning_is_bounded():
    classifier = GestureClassifier()
    combined = np.concatenate([
        _hand_features(0.1),
        np.zeros(63, dtype=np.float32),
    ])
    for index in range(5):
        classifier.classify_both_hands(combined, camera_id=f"camera-{index}")

    classifier.retain_cameras({"camera-1", "camera-3"})

    assert set(classifier._history) == {
        ("camera-1", 0),
        ("camera-3", 0),
    }


def test_shared_hand_extractor_is_serialized_across_cameras():
    from backend.inference.gesture_runtime import HandGestureRuntime

    class BlockingExtractor:
        def __init__(self):
            self.active = 0
            self.max_active = 0
            self.lock = threading.Lock()
            self._landmarker = object()

        def extract(self, _frame):
            with self.lock:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
            time.sleep(0.05)
            with self.lock:
                self.active -= 1
            return np.zeros(126, dtype=np.float32)

    extractor = BlockingExtractor()
    runtime = HandGestureRuntime(
        extractor,
        GestureClassifier(),
    )
    errors = []

    def worker():
        try:
            runtime.process(np.zeros((8, 8, 3), dtype=np.uint8), "camera")
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert extractor.max_active == 1


def test_hand_features_remain_camera_local_after_gesture_update():
    from backend.inference.gesture_runtime import HandGestureRuntime

    class FixedExtractor:
        def extract(self, _frame):
            return np.concatenate([
                _hand_features(0.1),
                np.zeros(63, dtype=np.float32),
            ])

    runtime = HandGestureRuntime(
        FixedExtractor(),
        GestureClassifier(),
    )
    frame = np.zeros((8, 8, 3), dtype=np.uint8)

    camera_0 = runtime.process(frame, "camera-0")
    camera_1 = runtime.process(frame, "camera-1")

    assert camera_0[0].shape == (TOTAL_HAND_FEATURE_SIZE,)
    assert camera_1[0].shape == (TOTAL_HAND_FEATURE_SIZE,)
    assert np.array_equal(camera_0[0], camera_1[0])
