import numpy as np

from backend.inference.feature_fusion import FUSED_FEATURE_SIZE
from backend.inference.temporal_runtime import TemporalRuntime


class FakeVoter:
    def __init__(self):
        self.features = []

    def add_feature(self, feature):
        self.features.append(feature)

    def predict(self):
        return 1, np.array([0.1, 0.8, 0.1], dtype=np.float32)


def test_temporal_runtime_predicts_per_camera():
    runtime = TemporalRuntime(
        class_names=["pick", "place", "inspect"],
        min_confidence=0.5,
        voter_factory=lambda: FakeVoter(),
    )

    prediction = runtime.update(
        "camera-0",
        np.zeros(FUSED_FEATURE_SIZE, dtype=np.float32),
    )

    assert prediction.ready is True
    assert prediction.action == "place"
    assert prediction.confidence == 0.8


def test_temporal_runtime_rejects_low_confidence():
    runtime = TemporalRuntime(
        class_names=["pick", "place", "inspect"],
        min_confidence=0.9,
        voter_factory=lambda: FakeVoter(),
    )

    prediction = runtime.update(
        "camera-0",
        np.zeros(FUSED_FEATURE_SIZE, dtype=np.float32),
    )

    assert prediction.ready is True
    assert prediction.action is None
    assert prediction.confidence == 0.8


def test_temporal_runtime_without_model_is_disabled():
    runtime = TemporalRuntime(model_path=None)

    prediction = runtime.update(
        "camera-0",
        np.zeros(FUSED_FEATURE_SIZE, dtype=np.float32),
    )

    assert prediction.ready is False
    assert prediction.action is None
