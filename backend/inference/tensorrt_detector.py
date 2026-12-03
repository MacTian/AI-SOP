"""TensorRT detector backend skeleton.

TensorRT engine execution is CUDA-device specific. This adapter keeps the
backend/factory contract and strict-failure behavior; the real session adapter
must be implemented and validated on a CUDA host with a compatible engine.
"""

from __future__ import annotations

from pathlib import Path

from backend.inference.onnx_detector import OnnxDetector


class TensorRtDetector(OnnxDetector):
    """YOLO detector backed by a TensorRT engine (skeleton)."""

    def _default_model_path(self) -> str:
        return self._config.tensorrt_engine_path

    def _check_provider(self):
        return

    def _create_session(self, path: Path):
        if self._session_factory is not None:
            return self._session_factory(str(path), ["TensorRT"])

        try:
            import tensorrt  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "TensorRT runtime is not installed"
            ) from exc

        raise RuntimeError(
            "TensorRT execution requires a CUDA host; provide a "
            "session_factory adapter or deploy the generated engine there"
        )
