# Runtime Metrics and Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add measured runtime evidence through health metrics and a
reproducible video benchmark.

**Architecture:** A thread-safe in-process metrics registry records inference
latency, frames, reconnects, and SOP events. Inference and camera components
feed the registry. A reusable benchmark module produces JSON latency and
throughput results from a video file.

**Tech Stack:** Python 3.10, OpenCV, FastAPI, pytest.

---

## Task 1: Metrics registry

**Files:**
- Create: `backend/observability/__init__.py`
- Create: `backend/observability/metrics.py`
- Create: `tests/test_metrics.py`

- [x] Record per-camera frame and inference latency samples.
- [x] Record reconnect counts and SOP event counts.
- [x] Produce snapshots with uptime, global counts, and per-camera latency.
- [x] Verify thread-safe updates and average/percentile calculations.

## Task 2: Instrument runtime

**Files:**
- Modify: `backend/inference/engine.py`
- Modify: `backend/camera/capture.py`
- Modify: `backend/main.py`
- Modify: `tests/test_api.py`

- [x] Add `camera_id` to `InferenceEngine`.
- [x] Record inference latency after each detection.
- [x] Record camera reconnect attempts.
- [x] Extend `/health` with metrics and camera runtime status.
- [x] Verify health exposes `metrics`, `camera_count`, and `inference_fps`.

## Task 3: Video benchmark

**Files:**
- Create: `backend/evaluation/__init__.py`
- Create: `backend/evaluation/benchmark.py`
- Create: `scripts/benchmark.py`
- Create: `tests/test_benchmark.py`
- Modify: `README.md`
- Modify: `README_zh.md`

- [x] Implement reusable `benchmark_video()` returning video metadata,
  processed FPS, latency mean/p50/p95/max, and detection counts.
- [x] Add a CLI accepting video path, model path, sample FPS, and max frames.
- [x] Test with an injected fake capture and detector.
- [x] Document the command and JSON output.

## Verification

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_metrics.py tests/test_benchmark.py tests/test_api.py -q
```

Commit:

```bash
git add backend scripts tests README.md README_zh.md docs/superpowers/plans
git commit -m "feat: add runtime metrics and video benchmarks"
```
