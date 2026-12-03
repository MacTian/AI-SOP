"""Tests for interchangeable temporal voter backends."""

import json
from types import SimpleNamespace

import numpy as np

from backend.inference.temporal_backend import (
    OnnxTemporalVoter,
    TemporalVoterBackend,
    create_temporal_voter,
)


class FakeSession:
    def __init__(self, probabilities):
        self.probabilities = np.asarray(probabilities, dtype=np.float32)
        self.last_input = None

    def get_inputs(self):
        return [SimpleNamespace(name="features", shape=[1, None, 4])]

    def run(self, _output_names, feed):
        self.last_input = feed["features"]
        return [self.probabilities]


def test_onnx_voter_satisfies_protocol_and_predicts(tmp_path):
    model = tmp_path / "temporal.onnx"
    model.write_bytes(b"fake-onnx")
    session = FakeSession([0.1, 0.8, 0.1])
    voter = OnnxTemporalVoter(
        str(model),
        window_sizes=[4],
        session_factory=lambda path, providers: session,
    ).load()

    assert isinstance(voter, TemporalVoterBackend)
    for _ in range(4):
        voter.add_feature(np.zeros(4, dtype=np.float32))

    class_index, probabilities = voter.predict()

    assert class_index == 1
    assert probabilities == [0.1, 0.8, 0.1]
    assert session.last_input.shape == (1, 4, 4)


def test_onnx_voter_waits_for_minimum_window(tmp_path):
    model = tmp_path / "temporal.onnx"
    model.write_bytes(b"fake-onnx")
    voter = OnnxTemporalVoter(
        str(model),
        window_sizes=[4],
        session_factory=lambda path, providers: FakeSession([1.0, 0.0]),
    ).load()

    voter.add_feature(np.zeros(4, dtype=np.float32))

    assert voter.predict() == (-1, [])


def test_factory_uses_onnx_for_onnx_models(tmp_path):
    model = tmp_path / "temporal.onnx"
    model.write_bytes(b"fake-onnx")

    voter = create_temporal_voter(
        model,
        window_sizes=[4],
        session_factory=lambda path, providers: FakeSession([0.2, 0.7, 0.1]),
    )

    assert isinstance(voter, OnnxTemporalVoter)


def test_factory_keeps_torch_path_for_other_models(monkeypatch, tmp_path):
    from backend.inference import lstm_classifier

    calls = {}

    class FakeVoter:
        def __init__(self, model, window_sizes=None):
            calls["model"] = model
            calls["window_sizes"] = window_sizes

    monkeypatch.setattr(
        lstm_classifier, "load_model", lambda path: f"model:{path}"
    )
    monkeypatch.setattr(lstm_classifier, "MultiScaleVoter", FakeVoter)

    model = tmp_path / "temporal.pt"
    model.write_bytes(b"fake-pt")

    voter = create_temporal_voter(model, window_sizes=[8, 16])

    assert isinstance(voter, FakeVoter)
    assert calls["model"] == f"model:{model}"
    assert calls["window_sizes"] == [8, 16]
