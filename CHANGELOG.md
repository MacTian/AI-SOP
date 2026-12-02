# Changelog

## Unreleased

### Added

- Persistent camera/SOP bindings with authenticated CRUD APIs.
- Automatic RTSP/device reconnect with bounded exponential backoff.
- Live per-camera temporal-model runtime and `expected_actions` SOP rules.
- Durable JSONL dead-letter storage with authenticated replay/delete APIs.

### Changed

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
