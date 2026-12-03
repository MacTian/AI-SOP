"""RKNN (Rockchip) detector backend skeleton.

Reuses the ONNX adapter's letterbox preprocessing, output decoding, and NMS,
swapping only the inference session for ``rknnlite``. Hardware validation on
an RK3588 board is required before production use.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from backend.inference.onnx_detector import OnnxDetector


class RknnDetector(OnnxDetector):
    """YOLO detector backed by RKNN Lite."""

    def _default_model_path(self) -> str:
        return self._config.rknn_model_path

    def _check_provider(self):
        # RKNN is the only provider; the ONNX provider name does not apply.
        return

    def _create_session(self, path: Path):
        if self._session_factory is not None:
            return self._session_factory(str(path), ["RKNN"])

        from rknnlite.api import RKNNLite

        runtime = RKNNLite()
        if runtime.load_rknn(str(path)) != 0:
            raise RuntimeError(f"Failed to load RKNN model: {path}")
        if runtime.init_runtime() != 0:
            raise RuntimeError("Failed to initialize RKNN runtime")
        return RknnSession(runtime)


class RknnSession:
    """Adapter exposing the ONNX session shape over RKNN Lite."""

    def __init__(self, runtime, input_size: tuple[int, int] = (640, 640)):
        self._runtime = runtime
        width, height = input_size
        self._shape = [1, 3, height, width]

    def get_inputs(self):
        return [SimpleNamespace(name="images", shape=self._shape)]

    def get_providers(self):
        return ["RKNN"]

    def run(self, _output_names, feed):
        return list(self._runtime.inference(inputs=[feed["images"]]))
