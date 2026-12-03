# AI-SOP Prioritized Optimization Roadmap

> Status: active
>
> Baseline: `feat/field-ready-p0`, created from `main@90759a7`

**Goal:** Move AI-SOP from a feature-rich prototype into a field-deployable,
open-source industrial SOP monitoring platform.

**Strategy:** Fix deployment foundations before adding more UI or model
features. The project already has broad functionality; the main gap is
repeatable field operation, integration surface, and evidence that the system
works on real production data.

---

## Priority Model

### P0 - Field-Ready Core

Target: 2-4 weeks.

These items block real pilots and must come before vendor-specific features.

| ID | Optimization | Why It Matters | Acceptance Signal |
|---|---|---|---|
| P0-1 | Universal camera source abstraction | The current implementation only opens integer camera devices | `0`, RTSP URL, and video file inputs are supported by the same capture layer |
| P0-2 | Per-camera SOP isolation and thread-safe detector use | Multi-camera mode currently shares SOP state and one detector instance | Each camera has independent SOP state, detector access, records, and events |
| P0-3 | Runtime health, metrics, and benchmark harness | Buyers need measured latency and false-alarm evidence, not screenshots | Health endpoint, frame latency, inference latency, reconnect count, and reproducible benchmark report |
| P0-4 | Generic event integration API | PLC/MES work needs a stable boundary before vendor adapters | Signed webhook and MQTT event sinks receive PASS/FAIL/timeout events |
| P0-5 | Release and CI discipline | No releases and stale baseline tests reduce trust | CI runs backend/frontend checks and a versioned release artifact is produced |

### P1 - Industrial Integration

Target: 1-2 months after P0.

| ID | Optimization | Why It Matters | Acceptance Signal |
|---|---|---|---|
| P1-1 | ONNX Runtime deployment path | PyTorch is not the best default for Windows industrial PCs and edge boxes | Same model runs through ONNX Runtime with documented CPU/GPU setup |
| P1-2 | RKNN and TensorRT adapters | Competitors already emphasize low-cost and high-performance edge inference | At least one RK3588 and one NVIDIA deployment guide with measured FPS |
| P1-3 | OPC UA and Modbus TCP bridge | Industrial users need machine signals and PLC handshakes | External bridge maps SOP events to tags and supports acknowledgement |
| P1-4 | Hikvision, Dahua, and Hikrobot stream presets | Most factories use RTSP or vendor SDKs rather than USB webcams | Presets validate common stream URLs and camera reconnect behavior |
| P1-5 | PostgreSQL, RBAC, and durable audit storage | SQLite is suitable for pilots but weak for multi-user deployments | PostgreSQL backend, admin/operator/viewer roles, and immutable event audit |

### P2 - Differentiation and Scale

Target: 2-3 months after P1.

| ID | Optimization | Why It Matters | Acceptance Signal |
|---|---|---|---|
| P2-1 | Temporal action model abstraction | YOLO + hand landmarks + LSTM is useful but not enough for complex actions | Detection, pose, and temporal classifiers are interchangeable plugins |
| P2-2 | Public benchmark suite | The project needs credible comparisons against research and competitors | Reproducible evaluation on Assembly101 or equivalent, with model card |
| P2-3 | Multi-site management | Enterprise competitors sell fleet-level visibility | Sites, cameras, SOP versions, and deployments are centrally managed |
| P2-4 | Plugin SDK and integration examples | Ecosystem adoption depends on third-party extensions | Documented camera, model, event-sink, and SOP-rule plugin contracts |

---

## Progress (2026-12-04)

- P1-1 ONNX Runtime: done (why: factory + adapter + strict mode + torch-optional
  deployment verified with onnxruntime).
- P1-4 vendor presets: done (Hikvision/Dahua/Hikrobot URIs, RTSP controls).
- P1-3 OPC UA/Modbus: done as an independent bridge with event_id idempotency
  and ack storage; real PLC validation pending hardware.
- P1-5 PostgreSQL/RBAC/audit: done for RBAC, audit hash chain, PG-compatible
  engine, and CI smoke; Alembic and SQLite→PG data migration remain.
- P1-2 RKNN/TensorRT: backend contracts and RKNN adapter skeleton; hardware
  FPS/numerical acceptance pending devices.
- P2-1 temporal abstraction: ONNX voter + factory done.
- P2-2 benchmark suite: manifest runner + model-card report done; public
  dataset evaluation pending.
- P2-4 plugin SDK: documented contracts in `docs/plugin-sdk.md`.
- P2-3 multi-site: deferred; design outline in
  `2026-12-04-p2-multi-site-design.md` (needs tenancy/topology decisions).

## Execution Order

1. P0-1 camera source abstraction.
2. P0-2 per-camera isolation and detector ownership.
3. P0-3 metrics and benchmark harness.
4. P0-4 webhook/MQTT event sinks.
5. P0-5 CI, release, and documentation.
6. P1 deployment and industrial connectivity work.
7. P2 model differentiation and multi-site scale.

Do not start P1 edge conversion until P0-3 provides a reproducible baseline.
Otherwise, performance claims cannot be compared across runtimes.

## Baseline Test Debt

The clean worktree baseline currently has 4 pre-existing test failures:

- `test_video_snapshot_no_camera`: test expects a public endpoint, application now requires auth.
- `test_training_start_and_stop`: test expects stop with zero frames to succeed, API returns 400.
- `test_training_result_empty`: test expects an empty result, API returns 404.
- `test_lstm_trainer`: local PyTorch/cuDNN runtime mismatch causes training failure.

These failures are tracked separately from P0-1 and must be resolved in P0-5.

