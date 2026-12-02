# P1 Runtime Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Complete the four P1 runtime tasks: explicit camera/SOP bindings,
RTSP reconnect supervision, live temporal-model inference, and durable
dead-letter replay.

**Architecture:** Each concern gets its own manager and API surface. The main
lifespan wires those managers into the existing camera, rule, and event
pipelines while preserving single-camera defaults.

**Tech Stack:** Python 3.10, FastAPI, Pydantic, PyTorch, pytest.

---

## Task 1: Camera/SOP bindings

**Files:**
- Create: `backend/sop/bindings.py`
- Create: `backend/api/bindings.py`
- Create: `tests/test_bindings.py`
- Modify: `backend/config.py`
- Modify: `backend/main.py`

- [x] Persist `{camera_id, sop_id}` bindings in YAML.
- [x] Provide authenticated list/create/delete endpoints.
- [x] Start only explicitly bound SOPs when cameras become active.
- [x] Keep manual `/api/monitor/start` available for ad-hoc runs.
- [x] Resynchronize instances after binding or SOP changes.

## Task 2: RTSP reconnect supervision

**Files:**
- Create: `tests/test_camera_reconnect.py`
- Modify: `backend/camera/capture.py`
- Modify: `backend/config.py`
- Modify: `backend/observability/metrics.py`

- [x] Reopen stream/device sources after consecutive read failures.
- [x] Use bounded exponential backoff and stop immediately on shutdown.
- [x] Expose reconnecting state and reconnect metrics.
- [x] Preserve existing behavior for finite video files.

## Task 3: Live temporal-model inference

**Files:**
- Create: `backend/inference/temporal_runtime.py`
- Create: `tests/test_temporal_runtime.py`
- Modify: `backend/sop/schema.py`
- Modify: `backend/sop/sop_manager.py`
- Modify: `backend/extractor/rule_engine.py`
- Modify: `backend/inference/lstm_trainer.py`
- Modify: `backend/main.py`
- Modify: `tests/test_rule_engine.py`

- [x] Load the trained LSTM model per application and keep per-camera feature
  buffers.
- [x] Store class names in model metadata.
- [x] Add optional `expected_actions` to SOP step rules.
- [x] Require matching temporal action when a step opts in.
- [x] Return temporal prediction and confidence to the runtime/candidate path.

## Task 4: Durable dead-letter replay

**Files:**
- Create: `backend/integrations/dead_letter.py`
- Create: `backend/api/integrations.py`
- Create: `tests/test_dead_letter.py`
- Modify: `backend/integrations/events.py`
- Modify: `backend/config.py`
- Modify: `backend/main.py`
- Modify: `tests/test_event_integration.py`

- [x] Persist failed events as JSONL with id, sink, timestamp, payload, and error.
- [x] Add authenticated list/replay/delete endpoints.
- [x] Replay through the original named sink without broadcasting to others.
- [x] Keep queue and dead-letter metrics in `/health`.

## Final Verification

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/ -q
cd frontend && npm ci && npm run build
```

Commit each task separately, then merge the branch after review.
