# Async Event Delivery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Move Webhook and MQTT delivery off the camera inference thread while
adding bounded queues, retries, dead-letter accounting, and shutdown flushing.

**Architecture:** `EventDispatcher` owns one independent worker and bounded
queue per sink. `emit()` only attempts a non-blocking enqueue. Each worker
delivers independently with exponential backoff, so a slow Webhook cannot block
MQTT or the monitoring loop.

**Tech Stack:** Python threads, `queue.Queue`, pytest, FastAPI lifecycle.

---

## Task 1: Async sink worker

**Files:**
- Modify: `backend/integrations/events.py`
- Modify: `tests/test_event_integration.py`

- [x] Add per-sink queue depth, delivered, failed-attempt, dropped, and
  dead-letter counters.
- [x] Retry failed delivery with bounded exponential backoff.
- [x] Expose `flush(timeout)` and `stop(flush_timeout)`.
- [x] Keep `emit(event_type, payload)` non-blocking.

Failure tests:

```python
def test_emit_does_not_block_on_slow_sink():
    ...
```

```python
def test_worker_retries_until_success():
    ...
```

Expected command:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_event_integration.py -q
```

## Task 2: Configuration and lifecycle

**Files:**
- Modify: `backend/config.py`
- Modify: `backend/main.py`
- Modify: `tests/test_api.py`

- [x] Add `SOP_EVENT_QUEUE_SIZE`, `SOP_EVENT_MAX_ATTEMPTS`,
  `SOP_EVENT_RETRY_BASE_SECONDS`, and `SOP_EVENT_SHUTDOWN_FLUSH_SECONDS`.
- [x] Build the dispatcher with those settings.
- [x] Flush and stop workers during application shutdown.
- [x] Include queue depths and delivery counters in `/health`.

## Task 3: Documentation and verification

**Files:**
- Modify: `README.md`
- Modify: `README_zh.md`
- Modify: `CHANGELOG.md`

- [x] Document asynchronous delivery, retry behavior, and queue metrics.
- [x] Run the full backend suite and frontend build.
- [x] Verify `/health` reports per-sink queue status.

Final verification:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/ -q
cd frontend && npm ci && npm run build
```

Commit:

```bash
git add backend tests README.md README_zh.md CHANGELOG.md \
  docs/superpowers/plans/2026-12-01-async-event-delivery.md
git commit -m "feat: deliver integration events asynchronously"
```
