"""Tests for the ONNX Runtime detector backend."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from backend.inference.onnx_detector import OnnxDetector


class FakeSession:
    def __init__(self, output, input_shape=(1, 3, 64, 64)):
        self._output = output
        self._input_shape = list(input_shape)
        self.last_input = None
        self.received_providers = None
        self.providers = ["CPUExecutionProvider"]

    def get_inputs(self):
        return [SimpleNamespace(name="images", shape=self._input_shape)]

    def run(self, output_names, feed):
        self.last_input = feed["images"]
        return [self._output]

    def get_providers(self):
        return self.providers


def _make_detector(
    tmp_path,
    session,
    *,
    names=None,
    strict=False,
    provider="CPUExecutionProvider",
    threshold=0.5,
):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-onnx")
    if names is not None:
        (tmp_path / "model.onnx.names.json").write_text(
            json.dumps(names), encoding="utf-8"
        )

    def factory(path, providers):
        session.received_providers = providers
        return session

    config = SimpleNamespace(
        onnx_model_path=str(model),
        onnx_class_names_path="",
        confidence_threshold=threshold,
        inference_provider=provider,
        inference_strict=strict,
    )
    detector = OnnxDetector(config=config, session_factory=factory)
    detector.load_model()
    return detector


def _raw_output(boxes_and_scores):
    """Build a (1, 4+nc, N) raw YOLO output from [(cx, cy, w, h, scores)]."""
    columns = [
        np.asarray([cx, cy, w, h, *scores], dtype=np.float32)
        for cx, cy, w, h, scores in boxes_and_scores
    ]
    return np.stack(columns, axis=-1)[None, ...]


def test_onnx_decodes_raw_output(tmp_path):
    output = _raw_output([
        (32, 32, 16, 16, (0.9, 0.1)),
        (10, 10, 4, 4, (0.1, 0.8)),
    ])
    detector = _make_detector(
        tmp_path, FakeSession(output), names=["person", "tool"]
    )
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    by_name = {det.class_name: det for det in result.detections}
    assert set(by_name) == {"person", "tool"}
    assert by_name["person"].bbox == (24, 24, 40, 40)
    assert by_name["person"].confidence == 0.9
    assert by_name["tool"].bbox == (8, 8, 12, 12)
    assert by_name["tool"].confidence == 0.8


def test_onnx_preprocesses_bgr_to_rgb_nchw(tmp_path):
    output = _raw_output([(32, 32, 8, 8, (0.9,))])
    session = FakeSession(output)
    detector = _make_detector(tmp_path, session, names=["person"])

    frame = np.full((64, 64, 3), (10, 20, 30), dtype=np.uint8)
    detector.detect(frame)

    assert session.last_input.shape == (1, 3, 64, 64)
    assert session.last_input.dtype == np.float32
    np.testing.assert_allclose(
        session.last_input[0, :, 0, 0],
        [30 / 255, 20 / 255, 10 / 255],
        atol=1e-6,
    )


def test_onnx_scales_letterboxed_coordinates(tmp_path):
    output = _raw_output([(32, 32, 8, 8, (0.9,))])
    detector = _make_detector(tmp_path, FakeSession(output), names=["person"])

    # 128x64 frame letterboxed into 64x64: scale 0.5, vertical pad 16.
    frame = np.zeros((64, 128, 3), dtype=np.uint8)
    result = detector.detect(frame)

    assert result.detections[0].bbox == (56, 24, 72, 40)


def test_onnx_applies_per_class_nms(tmp_path):
    output = _raw_output([
        (32, 32, 20, 20, (0.9,)),
        (34, 32, 20, 20, (0.8,)),
        (5, 5, 4, 4, (0.7,)),
    ])
    detector = _make_detector(tmp_path, FakeSession(output), names=["person"])
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert len(result.detections) == 2
    assert result.detections[0].confidence == 0.9


def test_onnx_decodes_end_to_end_output(tmp_path):
    output = np.array(
        [
            [10, 10, 20, 20, 0.9, 0],
            [5, 5, 9, 9, 0.2, 1],
            [30, 30, 40, 40, 0.8, 1],
        ],
        dtype=np.float32,
    )[None, ...]
    detector = _make_detector(
        tmp_path, FakeSession(output), names=["person", "tool"]
    )
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert len(result.detections) == 2
    assert result.detections[0].class_name == "person"
    assert result.detections[1].class_name == "tool"
    assert result.detections[1].bbox == (30, 30, 40, 40)


def test_onnx_falls_back_to_numeric_class_names(tmp_path):
    output = _raw_output([(32, 32, 8, 8, (0.9, 0.1))])
    detector = _make_detector(tmp_path, FakeSession(output), names=None)
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert result.detections[0].class_name == "0"


def test_onnx_strict_mode_requires_class_names_sidecar(tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-onnx")
    session = FakeSession(_raw_output([(32, 32, 8, 8, (0.9,))]))
    config = SimpleNamespace(
        onnx_model_path=str(model),
        onnx_class_names_path="",
        confidence_threshold=0.5,
        inference_provider="CPUExecutionProvider",
        inference_strict=True,
    )
    detector = OnnxDetector(config=config, session_factory=lambda p, pr: session)

    with pytest.raises(RuntimeError, match="Class names"):
        detector.load_model()


def test_onnx_end_to_end_uses_numeric_names_when_sidecar_is_short(tmp_path):
    output = np.array(
        [
            [10, 10, 20, 20, 0.9, 0],
            [30, 30, 40, 40, 0.8, 1],
        ],
        dtype=np.float32,
    )[None, ...]
    detector = _make_detector(
        tmp_path, FakeSession(output), names=["person"]
    )
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert [(det.class_name, det.bbox) for det in result.detections] == [
        ("person", (10, 10, 20, 20)),
        ("1", (30, 30, 40, 40)),
    ]


def test_onnx_large_anchor_output_is_not_mistaken_for_end_to_end(tmp_path):
    predictions = np.zeros((1001, 6), dtype=np.float32)
    predictions[0] = [32, 32, 16, 16, 0.9, 0.1]
    predictions[1] = [10, 10, 4, 4, 0.1, 0.8]
    detector = _make_detector(
        tmp_path, FakeSession(predictions[None, ...]), names=["person", "tool"]
    )
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    by_name = {det.class_name: det for det in result.detections}
    assert by_name["person"].bbox == (24, 24, 40, 40)
    assert by_name["tool"].bbox == (8, 8, 12, 12)


def test_onnx_malformed_names_sidecar_falls_back_to_numeric(tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-onnx")
    (tmp_path / "model.onnx.names.json").write_text("{not-json", encoding="utf-8")

    session = FakeSession(_raw_output([(32, 32, 8, 8, (0.9,))]))
    config = SimpleNamespace(
        onnx_model_path=str(model),
        onnx_class_names_path="",
        confidence_threshold=0.5,
        inference_provider="CPUExecutionProvider",
        inference_strict=False,
    )
    detector = OnnxDetector(config=config, session_factory=lambda p, pr: session)
    detector.load_model()
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert result.detections[0].class_name == "0"


def test_onnx_strict_mode_rejects_unavailable_provider(tmp_path):
    output = _raw_output([(32, 32, 8, 8, (0.9,))])
    session = FakeSession(output)
    session.providers = ["CPUExecutionProvider"]
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-onnx")

    config = SimpleNamespace(
        onnx_model_path=str(model),
        onnx_class_names_path="",
        confidence_threshold=0.5,
        inference_provider="CUDAExecutionProvider",
        inference_strict=True,
    )
    detector = OnnxDetector(config=config, session_factory=lambda p, pr: session)

    with pytest.raises(RuntimeError, match="CUDAExecutionProvider"):
        detector.load_model()


def test_onnx_missing_model_falls_back_to_mock(tmp_path):
    session = FakeSession(_raw_output([(32, 32, 8, 8, (0.9,))]))
    config = SimpleNamespace(
        onnx_model_path=str(tmp_path / "missing.onnx"),
        onnx_class_names_path="",
        confidence_threshold=0.5,
        inference_provider="CPUExecutionProvider",
        inference_strict=False,
        allow_mock_inference=True,
    )
    detector = OnnxDetector(config=config, session_factory=lambda p, pr: session)
    detector.load_model()

    assert detector.is_mock is True
    result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))
    assert len(result.detections) == 2


def test_onnx_missing_model_raises_in_strict_mode(tmp_path):
    config = SimpleNamespace(
        onnx_model_path=str(tmp_path / "missing.onnx"),
        onnx_class_names_path="",
        confidence_threshold=0.5,
        inference_provider="CPUExecutionProvider",
        inference_strict=True,
    )
    detector = OnnxDetector(config=config, session_factory=lambda p, pr: None)

    with pytest.raises(FileNotFoundError, match="ONNX model not found"):
        detector.load_model()


def test_onnx_runtime_import_failure_raises_in_strict_mode(tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake-onnx")
    config = SimpleNamespace(
        onnx_model_path=str(model),
        onnx_class_names_path="",
        confidence_threshold=0.5,
        inference_provider="CPUExecutionProvider",
        inference_strict=True,
    )

    def failing_factory(path, providers):
        raise ImportError("onnxruntime is not installed")

    detector = OnnxDetector(config=config, session_factory=failing_factory)

    with pytest.raises(RuntimeError, match="onnxruntime"):
        detector.load_model()


def test_onnx_passes_configured_provider(tmp_path):
    output = _raw_output([(32, 32, 8, 8, (0.9,))])
    session = FakeSession(output)
    _make_detector(
        tmp_path, session, names=["person"], provider="CUDAExecutionProvider"
    )

    assert session.received_providers == ["CUDAExecutionProvider"]
