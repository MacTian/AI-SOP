"""Temporal action backend contract, ONNX voter, and factory."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class TemporalVoterBackend(Protocol):
    """Interchangeable temporal voter (torch LSTM, ONNX, future backends)."""

    def add_feature(self, features: np.ndarray) -> None:
        """Append one fused feature vector."""

    def predict(self) -> tuple[int, list[float]]:
        """Return (class_index, probabilities); -1 when not ready."""


class OnnxTemporalVoter:
    """Multi-window LSTM voter backed by ONNX Runtime."""

    def __init__(
        self,
        model_path: str,
        window_sizes=None,
        providers=None,
        session_factory=None,
    ):
        self.model_path = str(model_path)
        self.window_sizes = list(window_sizes or (16, 32, 48))
        self.providers = list(providers or ["CPUExecutionProvider"])
        self._session_factory = session_factory
        self._session = None
        self._input_name = "input"
        self._buffer: list[np.ndarray] = []
        self._max_window = max(self.window_sizes)

    def load(self) -> "OnnxTemporalVoter":
        if self._session_factory is not None:
            self._session = self._session_factory(
                self.model_path, self.providers
            )
        else:
            import onnxruntime as ort

            self._session = ort.InferenceSession(
                self.model_path, providers=self.providers
            )
        inputs = self._session.get_inputs()
        if inputs:
            self._input_name = inputs[0].name or "input"
        return self

    def add_feature(self, features: np.ndarray) -> None:
        self._buffer.append(np.asarray(features, dtype=np.float32))
        if len(self._buffer) > self._max_window:
            del self._buffer[: len(self._buffer) - self._max_window]

    def predict(self) -> tuple[int, list[float]]:
        if self._session is None:
            return -1, []

        minimum = min(self.window_sizes)
        if len(self._buffer) < minimum:
            return -1, []

        window_probabilities = []
        for window in self.window_sizes:
            if len(self._buffer) < window:
                continue
            sequence = np.stack(self._buffer[-window:])[None, ...]
            outputs = self._session.run(
                None, {self._input_name: sequence}
            )
            probabilities = np.asarray(
                outputs[0], dtype=np.float64
            ).reshape(-1)
            total = float(probabilities.sum())
            if total > 0:
                probabilities = probabilities / total
            window_probabilities.append(probabilities)

        if not window_probabilities:
            return -1, []

        averaged = np.mean(window_probabilities, axis=0)
        return int(averaged.argmax()), averaged.tolist()


def create_temporal_voter(
    model_path,
    window_sizes=None,
    class_names=None,
    session_factory=None,
):
    """Create a temporal voter based on the model suffix.

    ``*.onnx`` uses ONNX Runtime; everything else keeps the torch LSTM path.
    """
    path = str(model_path)
    windows = list(window_sizes or (16, 32, 48))

    if path.lower().endswith(".onnx"):
        return OnnxTemporalVoter(
            path,
            window_sizes=windows,
            session_factory=session_factory,
        ).load()

    from backend.inference.lstm_classifier import MultiScaleVoter, load_model

    model = load_model(path)
    voter = MultiScaleVoter(model, window_sizes=windows)
    if class_names:
        voter.class_names = class_names
    return voter
