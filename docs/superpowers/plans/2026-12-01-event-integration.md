# Event Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add stable external event delivery so PLC/MES adapters can consume
AI-SOP state changes without coupling to the web UI.

**Architecture:** A dispatcher isolates sinks from the detection thread. The
first sinks are an HMAC-signed HTTP webhook and optional MQTT publisher. Sink
failures are counted and never interrupt monitoring.

**Tech Stack:** Python standard library, optional `paho-mqtt`, pytest.

---

## Task 1: Sink abstraction and dispatcher

**Files:**
- Create: `backend/integrations/__init__.py`
- Create: `backend/integrations/events.py`
- Create: `tests/test_event_integration.py`

- [x] Define a sink protocol with `emit(event_type, payload)`.
- [x] Implement an `EventDispatcher` that adds event metadata, isolates sink
  failures, and reports sink status.
- [x] Test successful fan-out and failure isolation.

## Task 2: Signed webhook

**Files:**
- Modify: `backend/integrations/events.py`
- Modify: `tests/test_event_integration.py`

- [x] POST JSON with `X-AI-SOP-Signature: sha256=<hmac>`.
- [x] Include timestamp and `X-AI-SOP-Event` headers.
- [x] Test signature and payload with a fake HTTP opener.

## Task 3: MQTT publisher

**Files:**
- Modify: `backend/integrations/events.py`
- Modify: `tests/test_event_integration.py`
- Modify: `requirements.txt`

- [x] Add an injectable MQTT publisher using `paho.mqtt.publish.single`.
- [x] Publish the complete envelope as JSON to the configured topic.
- [x] Test topic, payload, host, and port with a fake publisher.

## Task 4: Runtime wiring

**Files:**
- Modify: `backend/config.py`
- Modify: `backend/main.py`
- Modify: `README.md`
- Modify: `README_zh.md`
- Modify: `tests/test_api.py`

- [x] Add `SOP_WEBHOOK_URL`, `SOP_WEBHOOK_SECRET`, `SOP_MQTT_*` settings.
- [x] Build configured sinks during application startup.
- [x] Emit state changes and alerts with `camera_id`, `sop_id`, `step_id`,
  status, confidence, and timestamp.
- [x] Expose sink configuration/status in `/health`.

## Verification

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_event_integration.py tests/test_api.py::test_health -q
```

Commit:

```bash
git add backend tests requirements.txt README.md README_zh.md docs/superpowers/plans
git commit -m "feat: add signed webhook and MQTT event sinks"
```
