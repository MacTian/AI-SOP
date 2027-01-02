# Extension Points and Secondary Development Guide

> **Status:** these are stable internal extension contracts, not a dynamic
> plugin loader. AI SOP Monitor does not currently discover or load third-party
> packages at runtime; adding a backend, sink, or camera scheme requires a code
> change and a fork. The contracts below exist so forks can extend the pipeline
> without rewriting capture, rule evaluation, or state management.

## 1. Detector backend

Contract: `backend.inference.base.DetectorBackend`

```python
class MyDetector:
    def load_model(self, model_path: str | None = None) -> None: ...
    def detect(self, frame) -> DetectionResult: ...
    def annotate_frame(self, frame, result): ...   # BaseDetector provides this
    @property
    def is_mock(self) -> bool: ...
```

Steps:

1. Subclass `backend.inference.base.BaseDetector` to reuse annotation and mock
   detection.
2. Return `backend.inference.types.DetectionResult` with `Detection` entries.
3. Register in `backend.inference.factory.create_detector`.
4. Add a factory test plus an adapter test with an injected session/client.

Existing examples: `onnx_detector.py`, `rknn_detector.py`,
`tensorrt_detector.py`.

## 2. Temporal voter backend

Contract: `backend.inference.temporal_backend.TemporalVoterBackend`

```python
class MyVoter:
    def add_feature(self, features) -> None: ...
    def predict(self) -> tuple[int, list[float]]: ...
```

Pass it to `TemporalRuntime(voter_factory=lambda: MyVoter(...))`, or add a
suffix branch in `create_temporal_voter`. The runtime keeps one voter per
camera and handles buffering and confidence thresholds.

## 3. Event sink

Protocol (duck-typed; no base class required):

```python
class MySink:
    name = "mysink"

    def emit(self, event_type: str, payload: dict) -> None:
        ...
```

Add the sink in `build_event_dispatcher`. The dispatcher provides one bounded
queue per sink, exponential retry, dead-letter storage, and graceful shutdown
flushing. `event_id` is stable across retries and replays; use it for
idempotency.

## 4. Camera source scheme

Camera parsing lives in `backend/camera/source.py`. To add a vendor:

1. Add the scheme to `backend/camera/presets.py`.
2. Implement a URL builder and validate channel/profile/port.
3. Convert the vendor URI to a standard `rtsp://` URL in `source.py`.
4. Ensure the label passes through `_safe_url` (no credentials in logs/API).

Existing examples: `hikvision://`, `dahua://`, `hikrobot://`.

## 5. SOP rule fields

SOPs are YAML in `sop_definitions/`:

```yaml
steps:
  - step_id: step_1
    rule:
      expected_objects: ["board", "hand"]
      expected_gestures: ["pick_up"]
      expected_actions: ["screw_driver"]   # temporal model class
      min_confidence: 0.5
      required_count: 1
      confirm_frames: 3
```

`expected_actions` is optional; when present, the temporal voter must agree
before the step completes.

## Compatibility guidance

- Keep the `DetectionResult` / `Detection` fields backward compatible.
- New config fields use the `SOP_` prefix and safe defaults.
- Backends must support `SOP_INFERENCE_STRICT=true`: never silently degrade
  when the user explicitly requested a backend.
- Add tests alongside the extension: contract, selection, failure/fallback,
  and one real behavior test with an injected client.
