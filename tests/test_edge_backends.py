"""Edge backend skeletons (RKNN / TensorRT) and factory dispatch."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from backend.inference.factory import create_detector


def _config(backend="rknn", *, strict=False, allow_mock=False):
    return SimpleNamespace(
        inference_backend=backend,
        model_path="models/yolo26n.pt",
        onnx_model_path="models/yolo26n.onnx",
        rknn_model_path="models/yolo26n.rknn",
        tensorrt_engine_path="models/yolo26n.engine",
        onnx_class_names_path="",
        inference_provider="RKNN",
        inference_strict=strict,
        allow_mock_inference=allow_mock,
        inference_device="",
        confidence_threshold=0.5,
    )


class FakeSession:
    def __init__(self, output):
        self._output = output
        self.last_input = None

    def get_inputs(self):
        return [SimpleNamespace(name="images", shape=[1, 3, 64, 64])]

    def get_providers(self):
        return ["RKNN"]

    def run(self, _output_names, feed):
        self.last_input = feed["images"]
        return [self._output]


def _raw_output():
    prediction = np.zeros((1, 6, 2), dtype=np.float32)
    prediction[0, :, 0] = [32, 32, 16, 16, 0.9, 0.1]
    prediction[0, :, 1] = [10, 10, 4, 4, 0.1, 0.8]
    return prediction


def test_factory_dispatches_edge_backends():
    from backend.inference.rknn_detector import RknnDetector
    from backend.inference.tensorrt_detector import TensorRtDetector

    assert isinstance(create_detector(_config("rknn")), RknnDetector)
    assert isinstance(create_detector(_config("tensorrt")), TensorRtDetector)


def test_rknn_reuses_onnx_pipeline_with_injected_session(tmp_path):
    model = tmp_path / "model.rknn"
    model.write_bytes(b"fake-rknn")
    (tmp_path / "model.rknn.names.json").write_text(
        json.dumps(["person", "tool"]), encoding="utf-8"
    )
    config = _config("rknn")
    config.rknn_model_path = str(model)

    from backend.inference.rknn_detector import RknnDetector

    detector = RknnDetector(
        config=config,
        session_factory=lambda path, providers: FakeSession(_raw_output()),
    )
    detector.load_model()
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert detector.is_mock is False
    assert [(det.class_name, det.bbox) for det in result.detections] == [
        ("person", (24, 24, 40, 40)),
        ("tool", (8, 8, 12, 12)),
    ]


def test_rknn_missing_runtime_raises_in_strict_mode(tmp_path):
    model = tmp_path / "model.rknn"
    model.write_bytes(b"fake-rknn")
    config = _config("rknn", strict=True)
    config.rknn_model_path = str(model)

    from backend.inference.rknn_detector import RknnDetector

    detector = RknnDetector(config=config)

    with pytest.raises(RuntimeError, match="rknnlite|Failed to load"):
        detector.load_model()


def test_rknn_non_strict_falls_back_to_mock(tmp_path):
    model = tmp_path / "model.rknn"
    model.write_bytes(b"fake-rknn")
    config = _config("rknn", strict=False, allow_mock=True)
    config.rknn_model_path = str(model)

    from backend.inference.rknn_detector import RknnDetector

    detector = RknnDetector(config=config)
    detector.load_model()

    assert detector.is_mock is True
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))
    assert len(result.detections) == 2


def test_tensorrt_missing_runtime_raises_in_strict_mode(tmp_path):
    engine = tmp_path / "model.engine"
    engine.write_bytes(b"fake-engine")
    config = _config("tensorrt", strict=True)
    config.tensorrt_engine_path = str(engine)

    from backend.inference.tensorrt_detector import TensorRtDetector

    detector = TensorRtDetector(config=config)

    with pytest.raises(RuntimeError, match="TensorRT|tensorrt"):
        detector.load_model()


def test_tensorrt_non_strict_falls_back_to_mock(tmp_path):
    engine = tmp_path / "model.engine"
    engine.write_bytes(b"fake-engine")
    config = _config("tensorrt", strict=False, allow_mock=True)
    config.tensorrt_engine_path = str(engine)

    from backend.inference.tensorrt_detector import TensorRtDetector

    detector = TensorRtDetector(config=config)
    detector.load_model()

    assert detector.is_mock is True
