# Per-Camera SOP Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Ensure every camera owns independent detector access, SOP runtime
state, alerts, records, screenshots, and real-time events.

**Architecture:** Add a camera identity to `SopEvent`, key state-machine
instances by `(camera_id, sop_id)`, and create one detector per camera. The
main pipeline starts one SOP instance per active camera and threads
`camera_id` through persistence and APIs.

**Tech Stack:** Python 3.10, FastAPI, SQLAlchemy, Vue 3, pytest.

---

## Task 1: Camera-aware state machine

**Files:**
- Modify: `backend/extractor/event.py`
- Modify: `backend/sop/state_machine.py`
- Test: `tests/test_state_machine.py`

- [x] Add `camera_id: str = "default"` to `SopEvent` and include it in `to_dict()`.
- [x] Add `camera_id` to `SopInstance` and its state dictionary.
- [x] Key `StateMachineEngine` instances by `(camera_id, sop_id)`.
- [x] Update `start_sop`, `stop_sop`, `get_instance`, `get_all_states`,
  `process_event`, and `check_all_timeouts` to preserve default-camera
  compatibility.
- [x] Add tests proving two cameras running the same SOP complete independently.

Expected test command:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/test_state_machine.py -q
```

## Task 2: Camera-level multi-camera runtime

**Files:**
- Modify: `backend/camera/multi_camera.py`
- Test: `tests/test_multi_camera.py`

- [x] Parse `SOP_CAMERA_DEVICES` through `CameraSource`, not `int()`.
- [x] Generate stable camera IDs `camera-0`, `camera-1`, and so on.
- [x] Create one `Detector` per camera and prove the engine instances do not
  share detector instances.
- [x] Return camera descriptors containing `id` and display-safe source label.
- [x] Update camera dictionaries to use string IDs.

Expected test command:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/test_multi_camera.py -q
```

## Task 3: Thread camera identity through the runtime

**Files:**
- Modify: `backend/main.py`
- Modify: `backend/alert/manager.py`
- Modify: `backend/models/record.py`
- Modify: `backend/models/database.py`
- Modify: `backend/api/monitor.py`
- Modify: `backend/api/video.py`
- Modify: `backend/api/video_analysis.py`
- Test: `tests/test_api.py`
- Test: `tests/test_alert_manager.py`

- [x] Single-camera mode uses `camera_id="default"`.
- [x] Multi-camera callbacks call `on_detection(camera_id, result)`.
- [x] Each active camera starts one instance for every loaded SOP.
- [x] Detection events receive the originating `camera_id`.
- [x] Alerts carry `camera_id`.
- [x] `operation_records` gains a migrated `camera_id` column.
- [x] Monitor records/export and WebSocket events include `camera_id`.
- [x] Candidate cache is stored per camera and accepts an optional camera filter.
- [x] Screenshot saving reads the correct camera frame.

Expected test command:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_alert_manager.py tests/test_api.py -q
```

## Task 4: Frontend camera context and regression

**Files:**
- Modify: `frontend/src/components/SopProgress.vue`
- Modify: `frontend/src/views/Dashboard.vue`

- [x] Include `camera_id` in Vue list keys and visible labels.
- [x] Keep single-camera UI behavior unchanged.
- [x] Run backend camera/state/API tests and frontend build.
- [x] Run full backend suite; only the known 4 baseline failures may remain.

Expected verification:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/ -q
cd frontend && npm install && npm run build
```

## Task 5: Commit

```bash
git add backend frontend tests docs/superpowers/plans
git commit -m "feat: isolate SOP runtime per camera"
```
