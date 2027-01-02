# Changelog

## Unreleased

### Added

- Persist non-terminal SOP runtime progress to `SOP_STATE_PATH` atomically and
  restore matching instances on startup (definition hash and camera checked).
- Retain operation records and orphaned screenshots with scheduled cleanup,
  admin maintenance endpoints, disk-space reporting in `/health`, and backup /
  restore scripts plus a deployment runbook.
- Add SOP version history: saves and deletes archive the previous YAML, with
  list/detail/restore API endpoints and audit logging.
- Add Prometheus `/metrics` (optional `SOP_METRICS_TOKEN`), structured access
  logging with `X-Request-ID`, and optional JSON log output.
- Add an admin UI covering users, audit chain verification, alert rules,
  bindings, integration ACKs/dead letters, and storage maintenance; add
  pagination to operation history.
- Add recorded-data LSTM training: training sessions now capture fused
  features, sessions can be exported as `.npz`, and two endpoints train on
  recorded sessions or uploaded NPZ datasets with stratified validation
  accuracy, loss, and confusion matrix.
- Add Vitest component/store tests, a Chinese quick start, bilingual app shell
  and admin/history/login labels, and a PostgreSQL Compose override.
- Add `scripts/make_lstm_dataset.py` and `docs/training/lstm-dataset.md`.

### Changed

- Move offline video analysis, labeling inference, and LSTM training off the
  event loop; enforce upload size/count limits before reading or decoding.
- Fail closed when `SOP_ENVIRONMENT=production` and `SOP_SECRET_KEY` is unset.
- Add security headers (CSP, X-Content-Type-Options, X-Frame-Options,
  Referrer-Policy) and login failure rate limiting with temporary lockout.
- Clarify that `docs/plugin-sdk.md` documents internal extension points rather
  than a dynamic plugin loader; document the discrepancy in existing docs.
- CI now runs `pip check`, frontend tests, and PostgreSQL Compose config
  validation; Release runs frontend tests as well.

## 0.3.2 - 2026-12-20

### Fixed

- Pin direct Python runtime/Bridge dependencies to the verified versions,
  record the complete Python environment in `requirements.lock.txt`, pin
  Docker installs to the same versions, and run application/Bridge images as
  non-root UID 10001. Move production SOP/screenshot/Bridge-state data to
  named volumes writable by the runtime user; add a CI Docker demo build,
  startup, health-check, and teardown smoke job.
- Track authenticated Bridge heartbeats in `bridge_consumers` (Alembic 0011)
  and split integration health into sink configuration, Bridge liveness,
  degradation reasons, and per-status PLC ACK counts. MQTT sinks without a
  live Bridge are reported `degraded`; publish success is not PLC acceptance.
- Add Windows backend tests and Compose config validation (default plus
  Bridge profile) to CI.
- Own one authenticated WebSocket in the Vue app shell instead of disconnecting
  outside Dashboard; drive live alert toasts from a dedicated incoming-alert
  signal so REST history snapshots cannot replay old alerts, and unlock/resume
  audio on user interaction with timer/listener cleanup.
- Download trained models through the authenticated Axios client as a blob,
  restore active training polling/results after page refresh, clear every
  recording timer, and stop the YOLO UI only after a successful stop request.
- Resolve dev script repository roots correctly, make Vite proxy targets
  configurable via `VITE_API_PROXY_TARGET`, support Bridge MQTT/Modbus/OPC UA
  environment overrides, and mount the read-only example Bridge config in
  Compose so `bridge/config.yaml` no longer has to be pre-created.
- Surface operation-history load failures instead of showing an empty table,
  parse Windows screenshot paths, keep the labeling resize listener symmetric,
  and warn before unloading a page with unsaved in-memory annotations.
- Make integration ACKs unique per `(event_id, sink)`, queryable by sink, and
  enforce forward-only pending → timeout/failed → acked transitions with
  conflict rejection after acked. Rebuild legacy SQLite ACK tables.
- Re-enqueue `outbox` dead letters to all configured sinks with the original
  event_id, persist that ID in dead-letter records, and check MQTT publish
  return codes plus QoS 1 acknowledgement.
- Reject empty definitions, blank step IDs, and duplicate step IDs in the SOP
  schema; repair training step reorder so every step appears exactly once.
- Route offline video analysis and auto-labeling through the ModelManager's
  current detector and remove per-request reloads.
- Reload rules/cache after training saves a SOP and replace running instances
  when a definition changes; serve multi-camera snapshots from the requested
  camera.
- Persist terminal SOP instances in `sop_runs` with definition version/hash,
  completed/skipped counts, failed step IDs, and timestamps. Completion stats
  now report `completion_rate` from completed/terminal runs, while legacy
  step-event ratios remain separately named (`step_completion_rate`).
- Persist alert cooldown timestamps and escalation repeat counters in
  `alert_states` so restarts do not reset suppression or escalation timing.
- Backfill `media_tickets.token_version` for existing SQLite databases during
  startup so upgrades from v0.3.0 keep WebSocket and MJPEG media tickets
  working; register alert models in Alembic's environment metadata.
- Copy dataset snapshots as real files so training label remapping cannot
  mutate the original uploaded dataset through hard links.
- Honor `SOP_DEFAULT_CONFIRM_FRAMES` for new schema rules and YAML
  definitions without an explicit `confirm_frames`.
- Isolate alert persistence failures from the main terminal-record and
  outbox path, keep transient failure counters, stop loading all alert
  history into memory, and bound in-memory history.
- Start the bundled MQTT broker only in the explicit `bridge` profile; the
  default Compose stack no longer creates an implicit MQTT sink.
- Check Modbus exception responses on writes and disconnect failed clients
  before retry.

## 0.3.1 - 2026-12-20

### Added

- Persist alert rules, alert history, and acknowledgements in the database
  through `AlertStore`; allocate alert IDs from database-generated row IDs,
  preserve UTC timestamps on SQLite, and migrate both tables in
  `0008_alert_persistence`.
- Add persistent Compose volumes for runtime bindings and dead letters,
  datasets, and trained models; bundle a private Mosquitto broker for the
  Bridge profile.
- Add explicit zero-sink observability (`configured`, `unconfigured` outbox
  status, and failed `deliver_once`) instead of recording synthetic
  deliveries.

### Fixed

- Persist terminal step transitions only, so completed steps produce one
  `completed` record and accurate completion statistics while repeated
  matching frames no longer grow the record table.
- Enforce optional-step skipping, required-step timeout failure, whole-SOP
  `max_total_duration`, and due-deadline checks before accepting a hit;
  expose terminal `outcome` and prevent contradictory `completed_at` values.
- Make the four built-in SOP templates fail-closed examples with unique
  action requirements, object/gesture conditions, and explicit calibration
  warnings; enable strict order by default.
- Use explicit UTF-8 for SOP YAML and training text IO and make camera path
  assertions platform-neutral.
- Revoke active WebSockets and MJPEG streams after user deactivation,
  reactivation, role changes, or password changes; bump token versions for
  each and bind unredeemed media tickets to the issuing token version.
- Forward documented runtime settings through Compose `.env`, make Bridge
  follow `SOP_MQTT_BROKER`, filter non-SOP envelopes on the shared MQTT
  topic, and use the paho-mqtt v2 callback API.
- Include outbox, alert, and media-ticket state in the SQLite-to-PostgreSQL
  copier; require an Alembic-head target, copy in one transaction, avoid
  DDL during dry-run, and make `--force` a documented no-op that never
  overwrites a non-empty target.
- Broadcast a `sop_state` update immediately when the demo SOP auto-restarts,
  so the dashboard shows the replay cycle from `0%` instead of waiting for the
  next detection event.
- Add password-manager hints to login inputs and a hidden username field to
  the forced password-change form.
- Normalize .NET websocket URLs through `UriBuilder` and reject non-HTTP(S)
  base URLs explicitly.

### Changed

- Document all inference backends plus the demo replay and local-video loop
  settings in the Chinese/English READMEs and `CLAUDE.md`.
- Upgrade GitHub Actions to Node.js 24 releases: `checkout@v7.0.1`,
  `setup-python@v7.1.0`, and `setup-node@v7.2.0`.

### Tests

- Add regressions for terminal transition persistence, optional/total
  duration outcomes, deadline-before-hit races, template negative samples,
  alert persistence and ID allocation, WebSocket/MJPEG/ticket revocation,
  zero-sink outbox state, Compose/bridge wiring, UTF-8 IO, and migration
  coverage.
- Guard `ultralytics.*` imports through detection, assert lockfile versions,
  cover all demo replay branches, and add configuration/workflow/accessibility
  contracts.

## 0.3.0 - 2026-12-16

### Fixed

- Upgrade ECharts to 6.1, Vite to 8.4, and the Vue Vite plugin to 6.1 so the
  frontend dependency audit is clean; load only the chart modules used by the
  dashboard and enforce the Node.js 24 LTS baseline in CI and the Docker build.
- Add an administrator recovery runbook covering backup, secret provisioning,
  forced password rotation, credential cleanup, and incident handling without
  placing `SOP_ADMIN_RECOVERY_PASSWORD` in source control or logs.
- Detect unparseable administrator bcrypt hashes in `0007` migrations and
  startup checks, disable the affected account, and require explicit recovery
  through `SOP_ADMIN_RECOVERY_PASSWORD` before the application can boot
  without a usable administrator.
- Disable legacy `admin` accounts whose hash still matches `admin123` in new
  `0006` migrations and PostgreSQL startup, requiring an explicit
  `SOP_ADMIN_RECOVERY_PASSWORD` recovery path.
- Reject invalid SOP `max_total_duration` values at request validation instead
  of raising a 500 during endpoint construction.
- Enforce SOP rule and timing business bounds, and validate API-created steps
  directly through the full Pydantic schema instead of saving invalid values.
- Persist PLC write failures as unresolved Bridge notifications, retry them
  through the normal tick/state-store path, and suppress duplicate failed
  records after restart.
- Pin every downloadable training preset to the official Ultralytics release
  URL and SHA-256, validating cache hits, downloads, and the final loader path.
- Validate YOLO training start parameters with a Pydantic schema, derive the
  output directory only from the server-side dataset name, and reject path
  escapes and unsafe ranges.
- Persist a per-user `token_version`, include it in JWTs, and increment it on
  self-service or administrative password changes so previously issued tokens
  are revoked immediately.
- Force legacy `admin` accounts upgraded from older databases to change
  password once via the new `0005` security migration.
- Install the MediaPipe EGL/GLES runtime libraries and stop logging hand
  gesture recognition as enabled when model initialization actually fails.
- Update reachable frontend advisory paths by upgrading Axios, Vue, and
  PostCSS; the later ECharts 6.1 migration now covers the remaining chart
  advisory.
- Require PostgreSQL startup to match the single Alembic head instead of
  creating unversioned tables, and make concurrent integration ACK upserts
  idempotent under PostgreSQL.
- Persist bridge pending writes and completed event IDs in SQLite, resume
  deadlines after restart, serialize MQTT callback/tick access, and use a
  stable MQTT client ID with a persistent session.
- Persist SOP records and external messages in the same transaction, deliver
  them through a durable outbox with retry/dead states, and keep sink workers
  alive when dead-letter storage fails.
- Enforce single-flight training, reject active uploads, and train from an
  isolated immutable dataset snapshot that is cleaned up after completion.
- Route model activation through a unified ModelManager that preloads every
  candidate, locks out in-flight detection, atomically switches all live
  camera engines, and restores old detectors on failure.
- Replace long-lived JWT query parameters on MJPEG and WebSocket transports
  with short-lived, single-use, user/scope/resource-bound media tickets.
- Replace sequential WebSocket sends with bounded per-client queues and writer
  tasks, and use one bounded broadcast queue with explicit drop accounting.
- Move VideoCapture creation, reads, reconnects, and release into the capture
  thread; stop now reports timeout instead of releasing a capture during a
  blocked read.
- Default inference to strict mode, require an explicit
  `SOP_ALLOW_MOCK_INFERENCE=true` opt-in for mock data, and expose backend,
  provider, strict, mock, and degraded state through `/health`.
- Preserve every `StepRule` field when creating SOPs through the API,
  including gesture/action conditions and `confirm_frames`.
- Scope gesture motion history by camera and serialize the shared MediaPipe
  extractor so concurrent camera pipelines cannot contaminate each other's
  gestures or rewrite temporal features.
- Make `confirm_frames` require exactly N consecutive detection frames and
  reset the current step's hit counter on every missed inference frame.
- Stream dataset uploads with size limits, reject unsafe ZIP members and model
  payloads, and resolve training checkpoints only through preset names or a
  SHA-256-pinned service model registry.
- Require `SOP_INITIAL_ADMIN_PASSWORD` for first production startup, restrict
  `admin/admin123` to explicit demo mode, and force a password change before
  any other authenticated API is available.
- Serialize audit-chain appends, add a unique `prev_hash` index, and retry
  savepoint conflicts so concurrent requests cannot fork the hash chain.
- Reject viewer JWTs on the integration ACK endpoint; only admin/operator
  tokens or a valid device token may acknowledge.
- Keep the first observed bridge ack/timeout outcome (never downgrade acked
  to timeout), back off failed notifications, add edge-ack mode, validate
  required transports, and report write failures as `failed`.
- Install a PostgreSQL append-only audit trigger in the Alembic baseline and
  verify it in the PostgreSQL CI smoke test.
- Require class-name sidecars in ONNX strict mode; make raw/end-to-end
  detection independent of sidecar length and robust to large anchor counts.
- Treat SQLite datetimes as UTC during PostgreSQL migration.
- Isolate SOP/bindings/dead-letter state and require an explicit
  `SOP_TEST_DATABASE_URL` opt-in for PostgreSQL tests.

### Added

- Add an explicit offline `mock` inference backend, looping local-video demo,
  synthetic demo asset, pre-bound demo SOP, and standalone
  `docker-compose.demo.yml` that requires no camera, GPU, or model download.
- Add a production `.env.example`, deployment feedback forms, fork adaptation
  guide, .NET 8 HTTP/WebSocket integration guide, third-party license notices,
  and an adoption metrics review baseline.
- Interchangeable temporal voter contract with an ONNX multi-window voter
  and a suffix-based factory (torch path preserved).
- Benchmark suite runner (`scripts/benchmark_suite.py`) with a manifest and
  model-card wrapper for publishable edge comparisons.
- Plugin SDK documentation covering detector backends, temporal voters, event
  sinks, camera schemes, and SOP rule extension points; multi-site design
  outline recorded as deferred.
- RKNN and TensorRT backend contracts behind `SOP_INFERENCE_BACKEND`; RKNN
  reuses the ONNX preprocessing/decoding over `rknnlite`, TensorRT ships as a
  CUDA-host skeleton. Edge deployment and hardware acceptance notes are in
  `docs/deployment/edge-rknn-tensorrt.md`.
- Role-based access control (`admin`/`operator`/`viewer`), admin user
  management, active-user enforcement on REST and WebSocket, and
  `SOP_DATABASE_URL` support for PostgreSQL.
- Append-only audit trail (`audit_events`) with before/after payloads, IP/UA,
  SHA-256 hash-chain verification, and SQLite triggers rejecting updates and
  deletes.
- Alembic baseline migration (`0001_initial`) covering users, operation
  records, integration acks, audit events, and SQLite append-only triggers.
- SQLite → PostgreSQL data migration helper (`scripts/migrate_sqlite_to_postgres.py`)
  that preserves IDs, refuses non-empty targets, and resets PG sequences,
  with a backup/verify/rollback guide.
- Opt-in PostgreSQL CI smoke test and an isolated temporary SQLite database
  for the test suite.
- Stable `event_id` on SOP events and envelopes so retries/replays are
  idempotent for downstream PLCs.
- Integration acknowledgement contract: `integration_acks` storage plus
  authenticated `POST/GET /api/integrations/acks`, with optional device token.
- Optional `bridge/` sidecar: MQTT → OPC UA / Modbus tag writes, pending-ack
  tracking, timeout reporting, event deduplication, and a configurable
  status-code mapping.
- Vendor RTSP URI presets for Hikvision, Dahua, and Hikrobot, including
  channel/profile mapping, credential encoding, and redacted labels.
- Explicit `SOP_CAMERA_ENABLED`, `SOP_CAMERA_RTSP_TRANSPORT`, and
  `SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS` controls for field deployments and
  deterministic CI runs.
- ONNX Runtime detector backend (`SOP_INFERENCE_BACKEND=onnx`) with
  letterbox preprocessing, raw/end-to-end output decoding, per-class NMS,
  class-name sidecars, and provider selection.
- `DetectorBackend` protocol and `create_detector()` factory so torch and ONNX
  runtimes are interchangeable across single/multi-camera and benchmark paths.
- `SOP_INFERENCE_STRICT` mode that fails instead of silently falling back to
  mock when the requested backend or model is unavailable.
- ONNX export script (`scripts/export_onnx.py`) and ONNX-only dependency set
  (`requirements-onnx.txt`); PyTorch/LSTM imports are now lazy, so the app
  starts without torch when no temporal model is configured.
- Benchmark CLI `--backend/--provider/--device` flags and a `runtime` block in
  reports for direct PyTorch vs ONNX comparison.
- Persistent camera/SOP bindings with authenticated CRUD APIs.
- Automatic RTSP/device reconnect with bounded exponential backoff.
- Live per-camera temporal-model runtime and `expected_actions` SOP rules.
- Durable JSONL dead-letter storage with authenticated replay/delete APIs.

### Changed

- Pass `SOP_INITIAL_ADMIN_PASSWORD` and `SOP_SECRET_KEY` from the host
  environment into the production Compose service instead of requiring a
  manual override file; keep startup fail-closed for a missing initial
  administrator password and document the per-process secret fallback.
- Archive Vite's actual `static/` output in tagged releases instead of the
  nonexistent `frontend/dist/` path.
- Expose the runtime version from a single backend source in `/health` and keep
  frontend and backend package versions synchronized.
- Webhook and MQTT delivery now uses independent bounded queues, background
  workers, exponential retries, dead-letter accounting, and graceful shutdown
  flushing.
- Runtime health reports per-sink queue depth, delivery, failure, dropped, and
  dead-letter metrics.

## 0.2.0

Field-ready P0 release.

### Added

- Configurable USB, RTSP/HTTP, and video-file camera sources.
- Per-camera SOP state, detector ownership, alerts, records, screenshots, and
  WebSocket events.
- Runtime metrics for inference latency, throughput, reconnect count, and SOP
  events through `GET /health`.
- Reproducible video benchmark CLI with JSON latency and throughput reports.
- HMAC-signed webhook and optional MQTT event sinks.
- GitHub Actions CI and tag-triggered release artifacts.

### Fixed

- Browser video streams can authenticate with a query token.
- Empty training sessions return empty results instead of API errors.
- LSTM training defaults to CPU for deterministic deployments.
- SPA routing no longer shadows `/health`.
