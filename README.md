<div align="center">

# AI SOP Monitor

**Turn camera feeds into real-time SOP compliance signals.**

YOLO26 · PyTorch · FastAPI · Vue 3 · WebSocket · Docker

[中文文档](README_zh.md) | [English Documentation](README.md)

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vue 3](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)](https://vuejs.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![MIT License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[![GitHub stars](https://img.shields.io/github/stars/MacTian/AI-SOP?style=social)](https://github.com/MacTian/AI-SOP/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/MacTian/AI-SOP?style=social)](https://github.com/MacTian/AI-SOP/forks)

[Quick Start](#quick-start) · [Features](#features) · [Screenshots](#screenshots) · [API](#api-endpoints) · [Contributing](#contributing)

</div>

AI SOP Monitor is an open-source, end-to-end reference application for real-time SOP compliance monitoring. It combines USB/RTSP camera sources, YOLO26 object detection, configurable rules, a timeout-aware state machine, per-camera runtime isolation, multi-level alerts, audit history, and a live Vue dashboard. It also exposes runtime metrics, signed webhooks, MQTT events, and a video benchmark CLI.

> **Building an assembly, inspection, training, or industrial vision workflow?** Fork it, replace the demo SOP, and adapt the rules to your process.

## Why Developers Star and Fork It

- **A complete vertical slice, not another model demo** — camera capture, inference, event rules, SOP state, alerts, screenshots, SQLite records, REST API, WebSocket, and UI are already connected.
- **Field-oriented runtime** — RTSP/HTTP sources, reconnects, camera-scoped SOP state, timeout supervision, health metrics, and external event sinks are built in.
- **Try it without a camera or GPU** — mock detection mode and Docker Compose support let you start the full application without specialized hardware.
- **Fork-friendly extension points** — replace models, add SOP YAML rules, connect more cameras, or integrate your own alerting and storage.
- **A practical computer vision reference** — FastAPI + Vue 3 + PyTorch + OpenCV in one deployable project.

## Who Is It For

- Manufacturing, quality, and operations teams prototyping SOP compliance checks
- Computer vision and industrial automation engineers building a new workflow
- AI, robotics, and software engineering learners who want a complete CV application to study and extend

If that sounds useful, a star helps more builders discover the project, and a fork gives you a clean starting point for your own SOP rules.

> **Already running it?** Share a [deployment report](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml) (successes and failures are both welcome), or open a [feature request](https://github.com/MacTian/AI-SOP/issues/new?template=feature-request.yml). Ready to contribute code? Start from the good-first directions in [Contributing](#contributing).

## Screenshots

### Monitoring Dashboard

![Monitoring dashboard](docs/images/dashboard.png)

### SOP Editor

![SOP editor](docs/images/sop-editor.png)

### Operation History

![Operation history](docs/images/history.png)

## Features

### Core Capabilities
- **Flexible Camera Sources** — USB device index, RTSP/HTTP stream URL, local video file, or vendor URI presets (Hikvision/Dahua/Hikrobot) through `SOP_CAMERA_DEVICE`
- **Real-time Video Stream** — MJPEG camera feed with YOLO detection overlays and authenticated browser streaming
- **Per-Camera Runtime Isolation** — Each camera owns its detector, SOP state, alerts, screenshots, records, and WebSocket events
- **Explicit Camera/SOP Bindings** — Persist which SOP runs on each camera instead of starting every SOP everywhere
- **RTSP Reconnect Supervision** — Interrupted streams reopen with bounded exponential backoff
- **ONNX Runtime Backend** — Ship without PyTorch: `SOP_INFERENCE_BACKEND=onnx` runs an ultralytics-exported model through onnxruntime, with strict mode refusing silent mock fallback
- **SOP Lifecycle Control** — Start and stop SOP instances from the API or dashboard
- **SOP State Machine** — Tracks progress, strict ordering, hit-frame confirmation, and terminal timeout transitions
- **Timeout Supervisor** — Background sweep creates timeout events, alerts, records, and WebSocket updates
- **Hit Frame Confirmation** — Requires N consecutive frames of target detection to confirm step completion, preventing single-frame false triggers
- **Rule Engine** — Configurable detection rules (object types, confidence thresholds, quantity requirements)
- **Alert System** — Thread-safe multi-level alerts (info/warning/error/critical) with escalation, deduplication, and audio notifications
- **RBAC and Audit** — `admin` / `operator` / `viewer` roles, admin user management, and an append-only audit trail with a SHA-256 hash chain
- **Secure Bootstrap and Recovery** — A configured initial administrator password, mandatory first-login password change, legacy/default-hash lockdown, and an explicit recovery path for damaged administrator credentials
- **Immediate Session Revocation** — Password changes increment a per-user token version so previously issued JWTs stop working immediately

### Observability & Integration
- **Runtime Metrics** — `GET /health` exposes uptime, camera count, inference throughput, per-camera latency, reconnects, and SOP event counts
- **Video Benchmark CLI** — Reproducible latency and throughput reports from recorded video
- **Signed Webhooks** — HMAC-SHA256 signed event delivery with `X-AI-SOP-Signature` (see the [minimal HMAC receiver example](docs/integrations/webhook-hmac-receiver.md))
- **MQTT Events** — Optional MQTT publishing for MES, PLC bridges, or external automation
- **OPC UA / Modbus Bridge** — Optional sidecar maps SOP events to PLC tags, waits for an acknowledgement, and reports ack/timeout back through `POST /api/integrations/acks`
- **Non-Blocking Event Delivery** — One bounded queue per sink keeps slow Webhooks/MQTT away from camera inference
- **Retry and Dead-Letter Accounting** — Exponential retry, dropped-event counts, queue depth, and dead-letter metrics
- **Durable Dead-Letter Replay** — Failed events persist to JSONL and can be inspected, replayed, or deleted

### AI Recognition
- **YOLO26 Object Detection** — Default real-time detector for 80 object classes, with legacy YOLOv8 model support and mock mode for testing
- **MediaPipe Hand Landmarks** — Extracts 21 hand landmarks × 2 hands (126-dimensional feature vector)
- **LSTM Temporal Classifier** — Temporal action recognition based on YOLO + hand features
- **Live Temporal Runtime** — Per-camera feature buffers feed the trained temporal model during monitoring
- **Multi-scale Window Voting** — Prediction fusion across multiple window lengths (16/32/48 frames) to reduce recognition jitter
- **Top-3 Candidate Display** — Dashboard shows top 3 most likely steps with confidence scores in real-time

### YOLO Data Annotation & Model Training
- **Data Annotation** — Supports both **bounding box** and **polygon** annotation modes with mouse-based drawing, canvas zoom/pan, and undo functionality
- **Polygon Annotation** — Click to place vertices, double-click/right-click to close polygon, with vertex snapping for precise irregular target annotation
- **Model Training** — Upload ZIP datasets (supports bbox + polygon mixed format), configure training parameters, monitor training progress and metrics (loss/mAP) in real-time
- **Data Export** — Supports YOLO format (bbox + segmentation) and COCO JSON format
- **Domestic Mirror Acceleration** — YOLO training pre-trained weights are fetched from a domestic mirror (ghfast.top) when available
- **Model Management** — One-click model download or set as current detection model after training
- **YOLO Auto-annotation** — Generates annotation suggestions based on current detector

### Data Management
- **Automatic Screenshot Archiving** — Saves annotated frame screenshots when steps are completed
- **Operation Records** — SQLite storage of all detection events with filtering and query support
- **CSV Export** — One-click export of operation records to CSV
- **Data Visualization** — ECharts charts: detection timeline, status distribution, completion rate statistics

### SOP Management
- **Example SOP Templates** — 5 structural examples (electronic assembly, quality inspection, packaging, equipment operation, cable assembly). Every step requires an explicit temporal action label and fails closed without an action model; calibrate each template for the station before using it for production compliance decisions. See [SOP templates and scenario notes](docs/sop-templates.md).
- **SOP Editor** — Frontend visual SOP creation and editing
- **Training Function** — Record → Auto-analyze steps → Manual optimization → Save as SOP
- **Video File Analysis** — Upload video files for offline SOP compliance analysis

### Real-time Communication
- **WebSocket Push** — Frontend auto-refreshes progress, alerts, and candidate steps
- **Global Toast Notifications** — Alert pop-ups with Web Audio sound notifications
- **Short-lived Media Tickets** — Browser video and WebSocket transports use single-use tickets scoped to the user, transport, and camera resource instead of exposing long-lived JWTs in URLs

## System Requirements

> This project is a pilot/reference implementation. The production section
> below is a deployment target baseline, not a claim of industrial
> certification or safety approval.

### Development and Demo

| Component | Current baseline |
|-----------|------------------|
| Python | 3.12+ (CI, Release, Docker and Bridge runtime baseline) |
| Node.js | 22.12+ supported; Node.js 24 LTS required for release builds |
| Operating System | Windows 11 + WSL2, Ubuntu 22.04+, or the Docker development workflow |
| Camera | USB device, RTSP/HTTP stream, video file, or mock mode |
| GPU | Optional for development; production hardware must be benchmarked |

### Production Deployment Baseline

These are target requirements for a validated pilot. They do not mean the
current repository is already certified for 24/7 regulated production.

- **Operating system**: Ubuntu 24.04 LTS, Windows 11 IoT Enterprise LTSC, or an
  equivalent supported industrial OS. Avoid Windows 10 and WSL2 as a
  production runtime.
- **Runtime packaging**: run a digest-pinned container or signed application
  package. Do not install Node.js on the production host.
- **Runtime images**: the current Dockerfile uses Python 3.12 and Node.js 24.22
  build images. Revalidate both runtime baselines before a production release.
- **Compute**: fanless or industrial PC, UPS-backed power, sufficient SSD for
  screenshots and logs, thermal validation, and 24/7 burn-in testing. CPU, GPU,
  NPU, memory, and concurrent camera limits must be measured per deployment.
- **Cameras**: GigE Vision, USB3 Vision, RTSP, or vendor SDK. Prefer PoE and
  hardware trigger support when synchronization matters. RTSP-only monitoring
  may not meet high-cycle-time action verification.
- **Network**: dedicated VLAN, NTP, firewall rules, offline model/package
  installation, and recovery after network loss.
- **Storage**: PostgreSQL for multi-user or multi-line deployments. SQLite is
  acceptable only for single-node pilots with WAL, backup, retention, and
  disk-full handling.
- **Integration**: OPC UA, Modbus TCP, PLC, MES, and MQTT gateways must be
  validated for the specific plant. MQTT/Webhook support alone is not a PLC
  safety interface.
- **Security**: TLS, unique admin credentials, external secret management,
  least-privilege roles, audit retention, and signed updates.
- **Acceptance**: define camera resolution/FPS, end-to-end P95 latency,
  concurrent camera count, step accuracy, missed-step rate, false-alarm rate,
  and 24/7 stability targets before acceptance.

### Deployment Tiers

| Tier | Typical use | Current project status |
|------|-------------|------------------------|
| Development/demo | Single machine, offline video, prototype | Supported |
| Edge pilot | 1 workstation, 1-4 cameras, local network | Partially supported; harden OS, storage, UPS, and acceptance metrics |
| Production line | Multiple workstations, PLC/MES integration, audit | Not yet complete; PostgreSQL, RBAC, OPC UA/Modbus, and validation remain |
| Multi-site | Central management, HA, remote operations | Not yet supported |

This project must not be used as a safety interlock or as the sole basis for
regulatory/quality decisions without independent validation and human review.

## Quick Start

### Option 1: 3-minute offline demo

No camera, GPU, or model download is required after the image is built:

```bash
docker compose -f docker-compose.demo.yml up --build
```

Open `http://localhost:8000` and sign in with `admin / admin123`. The first
login forces a password change. The demo includes a synthetic looping video,
mock inference, the dashboard, and a demo SOP that restarts 3 seconds after
completion; `/health` reports `degraded/mock`. The demo binding lives inside
the image and resets when the container is recreated; mount your own
`SOP_BINDINGS_PATH` for persistent changes.

Reset the demo state with:

```bash
docker compose -f docker-compose.demo.yml down -v
```

### Option 2: Docker production or pilot deployment

```bash
cp .env.example .env
# Set SOP_INITIAL_ADMIN_PASSWORD and SOP_SECRET_KEY in .env
docker compose up --build
```

Production startup fails closed when the initial administrator password is
missing; it never falls back to demo credentials.

When `SOP_SECRET_KEY` is blank, the process generates an ephemeral signing key,
so issued JWTs become invalid after restart. Set a stable random value in
production.

RTSP, HTTP, and local-file deployments do not need `/dev/video0`. For a host USB
camera, run:

```bash
docker compose -f docker-compose.yml -f docker-compose.usb.yml up --build
```

### Option 3: Local SPA or development mode

```bash
# Python dependencies
pip install -r requirements.txt

# Node.js dependencies
source ~/.nvm/nvm.sh && nvm use
cd frontend && npm ci
```

```bash
# SPA mode (recommended, starts everything with one command)
./scripts/run_spa.sh
# → Frontend build → static/ → Backend unified service
# → Open browser: http://localhost:8000

# Development mode (frontend hot reload + backend)
./scripts/run_dev.sh
# → Backend: http://localhost:8000 + Frontend: http://localhost:5173
```

**SPA Mode (recommended):**

| URL | Description |
|-----|-------------|
| http://localhost:8000 | Full application (frontend + API + WebSocket) |
| http://localhost:8000/docs | Swagger API documentation |
| `http://localhost:8000/health` | Runtime and integration metrics |
| `http://localhost:8000/video/stream?ticket=<media-ticket>` | Authenticated MJPEG video stream |

**Development Mode:**

| URL | Description |
|-----|-------------|
| http://localhost:5173 | Frontend dev server (hot reload) |
| http://localhost:8000 | Backend API |

## Project Structure

```
sop-monitor/
├── backend/
│   ├── main.py                     # FastAPI entry point, lifecycle management
│   ├── config.py                   # Pydantic Settings configuration
│   ├── media_auth.py               # Single-use media ticket issue and validation
│   ├── audit.py                    # Append-only audit record helpers
│   ├── camera/
│   │   ├── capture.py              # OpenCV camera capture thread
│   │   ├── source.py               # Device/RTSP/file source parsing + credential-safe labels
│   │   ├── multi_camera.py         # Multi-camera manager
│   │   └── preprocessor.py         # Image preprocessing (resize, ROI, JPEG)
│   ├── inference/
│   │   ├── types.py                # Detection/DetectionResult contracts
│   │   ├── base.py                 # DetectorBackend protocol + shared annotation
│   │   ├── factory.py              # Backend factory (torch/onnx)
│   │   ├── detector.py             # YOLO26 detector (YOLOv8 compatible, with mock fallback)
│   │   ├── onnx_detector.py        # ONNX Runtime detector (letterbox + NMS)
│   │   ├── engine.py               # Inference engine (capture→preprocess→detect→annotate)
│   │   ├── model_manager.py        # Validated, atomic live model activation
│   │   ├── health.py               # Inference backend and degradation health contract
│   │   ├── hand_extractor.py       # MediaPipe hand landmark extraction
│   │   ├── feature_fusion.py       # YOLO + hand feature fusion
│   │   ├── lstm_classifier.py      # LSTM classifier + multi-scale voting
│   │   ├── lstm_trainer.py         # LSTM model trainer
│   │   ├── temporal_runtime.py     # Per-camera live temporal inference
│   │   ├── mock_data.py            # Synthetic training data generator
│   │   └── models/
│   │       └── hand_landmarker.task # MediaPipe hand detection model
│   ├── extractor/
│   │   ├── event.py                # SopEvent data class
│   │   └── rule_engine.py          # Detection→SOP step event mapping
│   ├── sop/
│   │   ├── schema.py               # SOP Pydantic models (with confirm_frames)
│   │   ├── state_machine.py        # SOP state machine (hit-frame confirmation)
│   │   ├── sop_manager.py          # SOP YAML file CRUD
│   │   └── bindings.py             # Persistent camera/SOP bindings
│   ├── alert/
│   │   └── manager.py              # Alert management (deduplication, escalation, rules)
│   ├── observability/
│   │   └── metrics.py              # Thread-safe runtime metrics
│   ├── evaluation/
│   │   └── benchmark.py            # Reproducible video benchmark
│   ├── integrations/
│   │   ├── events.py               # Async signed webhook + MQTT sinks
│   │   ├── outbox.py               # Durable transactional integration outbox
│   │   └── dead_letter.py          # Durable failed-event JSONL store
│   ├── training/
│   │   ├── session.py              # Training recording session
│   │   └── analyzer.py             # Step auto-recognition algorithm
│   ├── api/
│   │   ├── auth.py                 # JWT auth (login + user info)
│   │   ├── ws.py                   # WebSocket real-time push
│   │   ├── sop.py                  # SOP REST API + templates
│   │   ├── monitor.py              # Monitor data + records query + CSV export + candidates
│   │   ├── bindings.py             # Camera/SOP binding CRUD
│   │   ├── integrations.py         # Dead-letter list/replay/delete
│   │   ├── video.py                # MJPEG stream + snapshots + multi-camera
│   │   ├── video_analysis.py       # Video file upload analysis
│   │   ├── alert_config.py         # Alert rule CRUD
│   │   ├── stats.py                # Statistics API (ECharts data source)
│   │   ├── training.py             # Training API (recording + LSTM training)
│   │   ├── labeling.py             # YOLO data annotation API (auto-labeling)
│   │   └── yolo_training.py        # YOLO model training API (dataset + training + model management)
│   └── models/
│       ├── database.py             # SQLite init + auto-migration + admin seed
│       ├── audit.py                # Audit event ORM and hash-chain helpers
│       ├── media_ticket.py         # Single-use browser media tickets
│       ├── outbox.py               # Durable outbound event records
│       ├── record.py               # OperationRecord ORM (with screenshot_path)
│       └── user.py                 # User ORM (username, hashed_password, role)
├── alembic/
│   ├── env.py                      # Migration environment
│   └── versions/                   # 0001-0007 schema and security migrations
├── frontend/src/
│   ├── views/
│   │   ├── Dashboard.vue           # Main monitor (video + progress + alerts + Top3 + video analysis)
│   │   ├── ChangePassword.vue      # Mandatory first-login and self-service password change
│   │   ├── SopEditor.vue           # SOP creation/editing/deletion
│   │   ├── History.vue             # Operation records (screenshot viewing + CSV export)
│   │   ├── Training.vue            # Training page (recording + LSTM training)
│   │   ├── Labeling.vue            # YOLO data annotation (image upload + canvas drawing + auto-labeling)
│   │   ├── ModelTraining.vue       # YOLO model training (dataset upload + training monitoring + model download)
│   │   └── Login.vue               # Authentication page
│   ├── components/
│   │   ├── VideoStream.vue         # Video stream component
│   │   ├── SopProgress.vue         # SOP progress + hit-frame progress
│   │   ├── AlertPanel.vue          # Alert panel
│   │   ├── AlertToast.vue          # Global toast + web audio
│   │   ├── StatsChart.vue          # ECharts statistics chart
│   │   ├── StepEditor.vue          # Drag-and-drop step editor
│   │   └── TemplateSelector.vue    # Template selection popup
│   ├── api/http.js                 # Axios instance + JWT interceptor
│   ├── composables/useWebSocket.js # Auto-reconnect WebSocket
│   └── stores/
│       ├── monitor.js              # Pinia monitor state
│       └── auth.js                 # Pinia auth state
├── sop_definitions/
│   ├── example_assembly.yaml       # Example SOP
│   └── templates/                  # 5 example templates (calibrate per station)
├── tests/                          # Backend security, API, migration, and runtime tests
├── scripts/                        # Startup + benchmark scripts
├── Dockerfile                      # Multi-stage build (frontend + backend)
├── docker-compose.yml              # Docker Compose service definition
└── requirements.txt                # Python dependency list
```

## SOP Definition File

SOP uses YAML format, stored in `sop_definitions/` directory:

```yaml
sop_id: example_assembly
name: "PCB Assembly Example"
steps:
  - step_id: step_1
    name: "Pick up PCB board"
    order: 0
    timeout: 60
    rule:
      expected_objects: ["board", "hand"]
      min_confidence: 0.6
      required_count: 1
      confirm_frames: 3    # Consecutive frames required for confirmation
      expected_actions: ["pick_up"]  # Optional temporal-model gate
```

## API Endpoints

### Authentication
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/auth/login` | Login (form-data: username, password) |
| GET | `/api/auth/me` | Get current user info and password-change state |
| POST | `/api/auth/change-password` | Change the current password and revoke older JWTs |
| POST | `/api/auth/media-ticket` | Issue a short-lived single-use ticket for video or WebSocket access |
| GET/POST | `/api/auth/users` | List or create users (admin only) |
| PATCH | `/api/auth/users/{id}` | Update role, password, or active state (admin only) |

### SOP Management
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/sop/list` | List all SOPs |
| GET | `/api/sop/{sop_id}` | Get SOP details |
| POST | `/api/sop/` | Create/update SOP |
| DELETE | `/api/sop/{sop_id}` | Delete SOP |
| GET | `/api/sop/templates/list` | List templates |
| POST | `/api/sop/templates/{id}/use` | Create SOP from template |

### Monitor Data
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/monitor/status?camera_id=` | Current SOP statuses, optionally filtered by camera |
| POST | `/api/monitor/start/{sop_id}?camera_id=default` | Start a SOP instance on one camera |
| POST | `/api/monitor/stop/{sop_id}?camera_id=` | Stop one camera instance, or all instances when omitted |
| GET | `/api/monitor/sop/{sop_id}/state?camera_id=default` | Get one camera's SOP state |
| GET | `/api/monitor/detection/candidates?camera_id=` | Top-3 candidates, globally or for one camera |
| GET | `/api/monitor/detection/temporal?camera_id=` | Latest temporal prediction per camera |
| GET | `/api/monitor/records` | Operation records query |
| GET | `/api/monitor/records/export` | CSV export |
| GET | `/api/monitor/alerts` | Recent alerts list |
| POST | `/api/monitor/alerts/{alert_id}/acknowledge` | Acknowledge an alert |

### Camera/SOP Bindings
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/bindings/` | List persistent camera/SOP bindings |
| POST | `/api/bindings/` | Create or update a binding |
| DELETE | `/api/bindings/{camera_id}/{sop_id}` | Delete a binding |

### Dead Letters
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/integrations/dead-letters` | List persisted failed events |
| POST | `/api/integrations/dead-letters/{id}/replay` | Replay through the original named sink |
| DELETE | `/api/integrations/dead-letters/{id}` | Delete a dead-letter record |

### Video
| Method | Path | Description |
|--------|------|-------------|
| GET | `/video/stream?ticket=` | MJPEG video stream using Bearer header or scoped ticket |
| GET | `/video/snapshot?ticket=` | Single JPEG snapshot using Bearer header or scoped ticket |
| GET | `/screenshots/{filename}` | Get screenshot file with Bearer header |
| GET | `/video/cameras` | List active camera IDs and display-safe source labels |
| GET | `/video/stream/{camera_id}?ticket=` | Specific camera MJPEG stream |
| POST | `/api/video/analyze` | Upload video file for analysis |

Live video endpoints accept `Authorization: Bearer <JWT>` for API clients, or a
short-lived one-use `?ticket=` minted by `POST /api/auth/media-ticket`.
General JWT query parameters are rejected. Browser `<img>` and WebSocket
clients use tickets scoped to the user, transport, and camera/resource.

### Training
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/training/start` | Start training recording |
| POST | `/api/training/stop` | Stop recording + analyze |
| GET | `/api/training/status` | Current training status |
| GET | `/api/training/result` | Latest analysis result |
| POST | `/api/training/reset` | Reset the training session |
| POST | `/api/training/save` | Save as SOP |
| POST | `/api/training/lstm/train` | Train LSTM model |
| GET | `/api/training/lstm/status` | LSTM training status |

### YOLO Data Annotation
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/label/auto` | Single image YOLO auto-labeling (returns bbox suggestions) |
| POST | `/api/label/batch` | Batch image YOLO auto-labeling |

**Annotation Types:**
- **Bounding Box (box)** — Drag to draw, YOLO format: `class cx cy w h`
- **Polygon (polygon)** — Click to place vertices, close with double-click/right-click, YOLO segmentation format: `class x1 y1 x2 y2 ...`

### YOLO Model Training
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/training/yolo/dataset/upload` | Upload dataset ZIP |
| POST | `/api/training/yolo/start` | Start YOLO training |
| POST | `/api/training/yolo/stop` | Stop training |
| GET | `/api/training/yolo/status` | Training status and metrics |
| GET | `/api/training/yolo/gpu-info` | GPU availability information |
| GET | `/api/training/yolo/download` | Download trained model |
| POST | `/api/training/yolo/use` | Set as current detection model |

### Statistics & Alerts
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stats/summary` | Overall statistics summary |
| GET | `/api/stats/timeline` | Timeline data |
| GET | `/api/stats/detections` | Detection statistics |
| GET | `/api/stats/sop/{sop_id}/completion` | SOP completion statistics |
| GET | `/api/alerts/rules` | Alert rules |
| POST | `/api/alerts/rules` | Create alert rule |
| DELETE | `/api/alerts/rules/{sop_id}/{step_id}` | Delete alert rule |
| POST | `/api/alerts/acknowledge-all` | Acknowledge all alerts |

### Health
| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Camera count, inference throughput, latency, reconnect and event metrics |

## Configuration

Configure via environment variables or `.env` file (prefix `SOP_`):

| Variable | Default | Description |
|----------|---------|-------------|
| `SOP_CAMERA_DEVICE` | 0 | Local camera index, RTSP/HTTP stream URL, or video file path |
| `SOP_CAMERA_DEVICES` | "" | Multi-camera sources (comma-separated device indices, stream URLs, or vendor URIs) |
| `SOP_CAMERA_ENABLED` | true | Set `false` to run API-only without touching camera devices |
| `SOP_CAMERA_LOOP_FILE` | false | Loop local video files at EOF; only applies to file sources |
| `SOP_CAMERA_RTSP_TRANSPORT` | "" | RTSP transport: `tcp`, `udp`, or blank for ffmpeg default |
| `SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS` | 10 | RTSP open/read timeout applied through ffmpeg |
| `SOP_CAMERA_FPS` | 15 | Capture frame rate |
| `SOP_CAMERA_READ_FAILURES_BEFORE_RECONNECT` | 10 | Consecutive reads before reconnect |
| `SOP_CAMERA_RECONNECT_INITIAL_SECONDS` | 1 | Initial reconnect delay |
| `SOP_CAMERA_RECONNECT_MAX_SECONDS` | 30 | Maximum reconnect delay |
| `SOP_CAMERA_START_TIMEOUT_SECONDS` | 15 | Maximum wait for the capture thread to open the source |
| `SOP_CAMERA_STOP_WAIT_SECONDS` | 12 | Maximum wait for the capture thread to finish and release |
| `SOP_MODEL_PATH` | models/yolo26n.pt | YOLO model path |
| `SOP_CONFIDENCE_THRESHOLD` | 0.5 | Detection confidence threshold |
| `SOP_INFERENCE_INTERVAL` | 0.5 | Inference interval (seconds) |
| `SOP_INFERENCE_BACKEND` | torch | Detector runtime: `torch`, `onnx`, `rknn`, `tensorrt`, or `mock` |
| `SOP_ONNX_MODEL_PATH` | models/yolo26n.onnx | ONNX detector model path |
| `SOP_ONNX_CLASS_NAMES_PATH` | "" | Class-name sidecar (defaults to `<model>.names.json`) |
| `SOP_INFERENCE_PROVIDER` | CPUExecutionProvider | ONNX Runtime provider |
| `SOP_INFERENCE_DEVICE` | "" | Torch device (e.g. `cpu`, `cuda:0`); blank = auto |
| `SOP_INFERENCE_STRICT` | true | Fail closed when model or runtime validation fails |
| `SOP_ALLOW_MOCK_INFERENCE` | false | Explicitly allow mock inference and report degraded health |
| `SOP_RKNN_MODEL_PATH` | models/yolo26n.rknn | RKNN model path (RK3588) |
| `SOP_TENSORRT_ENGINE_PATH` | models/yolo26n.engine | TensorRT engine path (CUDA host) |
| `SOP_MODEL_REGISTRY_PATH` | models/trusted_models.json | SHA-256 registry for non-preset trusted `.pt` models |
| `SOP_TRAINING_UPLOAD_MAX_BYTES` | 536870912 | Maximum dataset ZIP upload size |
| `SOP_TRAINING_ZIP_MAX_UNCOMPRESSED_BYTES` | 8589934592 | Maximum extracted dataset size |
| `SOP_TRAINING_ZIP_MAX_MEMBERS` | 20000 | Maximum ZIP member count |
| `SOP_TRAINING_ZIP_MAX_COMPRESSION_RATIO` | 100 | Maximum compression ratio for large members |
| `SOP_TRAINING_ZIP_EXTRACT_TIMEOUT_SECONDS` | 300 | Dataset extraction timeout |
| `SOP_TRAINING_MIN_FREE_BYTES` | 1073741824 | Free-space reserve required before extraction |
| `SOP_LSTM_MODEL_PATH` | backend/inference/models/lstm_step_classifier.pt | Temporal model path |
| `SOP_LSTM_MIN_CONFIDENCE` | 0.5 | Minimum temporal-model action confidence |
| `SOP_DEFAULT_CONFIRM_FRAMES` | 3 | Default hit-frame confirmation count |
| `SOP_STRICT_ORDER` | true | Strict order mode (default: reject out-of-order steps; disable only for explicit demos/evaluation) |
| `SOP_ALERT_COOLDOWN` | 30 | Alert deduplication cooldown (seconds) |
| `SOP_TIMEOUT_CHECK_INTERVAL` | 2 | Seconds between timeout supervisor sweeps |
| `SOP_WEBSOCKET_QUEUE_SIZE` | 64 | Maximum queued messages per WebSocket client |
| `SOP_WEBSOCKET_SEND_TIMEOUT_SECONDS` | 2 | Per-client send timeout before disconnect |
| `SOP_WEBSOCKET_BROADCAST_QUEUE_SIZE` | 1000 | Bounded process-wide real-time broadcast queue |
| `SOP_SECRET_KEY` | Auto-generated if unset | JWT signing key (set a stable random value in production) |
| `SOP_TOKEN_EXPIRE_MINUTES` | 480 | Token expiration (minutes) |
| `SOP_MEDIA_TICKET_TTL_SECONDS` | 30 | Lifetime of one-use MJPEG/WebSocket tickets |
| `SOP_INITIAL_ADMIN_PASSWORD` | "" | Required on first production startup; user must change it after login |
| `SOP_ADMIN_RECOVERY_PASSWORD` | "" | Recovery-only password for a legacy default admin; at least 12 characters and not `admin123` |
| `SOP_DEMO_MODE` | false | Explicit demo mode; only this mode permits the documented demo credentials |
| `SOP_DEMO_REPEAT_SOP` | false | Restart a completed SOP automatically when in demo mode |
| `SOP_DEMO_REPEAT_DELAY_SECONDS` | 3 | Delay before replaying a completed demo SOP, in seconds |
| `SOP_DATABASE_URL` | sqlite:///./sop_monitor.db | SQLAlchemy URL; PostgreSQL uses `postgresql+psycopg://user:pass@host/db` |
| `SOP_BINDINGS_PATH` | sop_bindings.yaml | Persistent camera/SOP binding file |
| `SOP_WEBHOOK_URL` | "" | Optional signed event webhook URL |
| `SOP_WEBHOOK_SECRET` | "" | HMAC secret for webhook signatures |
| `SOP_MQTT_BROKER` | "" | Optional MQTT broker hostname |
| `SOP_MQTT_PORT` | 1883 | MQTT broker port |
| `SOP_MQTT_TOPIC` | ai-sop/events | MQTT event topic |
| `SOP_MQTT_USERNAME` | "" | MQTT username |
| `SOP_MQTT_PASSWORD` | "" | MQTT password |
| `SOP_INTEGRATION_ACK_TOKEN` | "" | Optional device token accepted by `POST /api/integrations/acks` |
| `SOP_EVENT_QUEUE_SIZE` | 1000 | Maximum queued events per external sink |
| `SOP_EVENT_MAX_ATTEMPTS` | 3 | Delivery attempts before dead-lettering |
| `SOP_EVENT_RETRY_BASE_SECONDS` | 1 | Initial exponential-backoff delay |
| `SOP_EVENT_RETRY_MAX_SECONDS` | 30 | Maximum retry delay |
| `SOP_EVENT_SHUTDOWN_FLUSH_SECONDS` | 5 | Graceful shutdown flush timeout |
| `SOP_OUTBOX_POLL_INTERVAL_SECONDS` | 0.2 | Durable integration outbox polling interval |
| `SOP_DEAD_LETTER_PATH` | dead_letters.jsonl | Durable failed-event store |
| `SOP_ENVIRONMENT` | development | Set `production` to fail closed when `SOP_SECRET_KEY` is unset |
| `SOP_STATE_PATH` | sop_state.json | In-flight SOP snapshot persisted across restarts |
| `SOP_LOGIN_RATE_LIMIT_ATTEMPTS` | 5 | Failed logins before temporary lockout |
| `SOP_LOGIN_RATE_LIMIT_WINDOW_SECONDS` | 300 | Login failure counting window |
| `SOP_LOGIN_LOCKOUT_SECONDS` | 900 | Login lockout duration after repeated failures |
| `SOP_VIDEO_ANALYSIS_MAX_BYTES` | 536870912 | Maximum offline video upload size |
| `SOP_LABELING_MAX_IMAGE_BYTES` | 20971520 | Maximum labeling image upload size |
| `SOP_LABELING_MAX_BATCH_FILES` | 100 | Maximum files per labeling batch |
| `SOP_RETENTION_ENABLED` | true | Enable scheduled cleanup of expired records/screenshots |
| `SOP_RECORD_RETENTION_DAYS` | 90 | Operation record retention (days) |
| `SOP_SCREENSHOT_RETENTION_DAYS` | 30 | Orphaned screenshot retention (days) |
| `SOP_RETENTION_MAX_DELETE_PER_RUN` | 5000 | Upper bound per cleanup run |
| `SOP_RETENTION_CHECK_INTERVAL_SECONDS` | 3600 | Retention worker interval |
| `SOP_DISK_MIN_FREE_PERCENT` | 10 | Free-space warning threshold reported by `/health` |
| `SOP_METRICS_TOKEN` | "" | Optional bearer token protecting `GET /metrics` |
| `SOP_LOG_JSON` | false | Emit structured JSON access logs |
| `SOP_ACCESS_LOG_ENABLED` | true | Log one line per HTTP request with `X-Request-ID` |
| `SOP_EXPORT_MAX_ROWS` | 100000 | Maximum rows returned by CSV export |

## Testing

```bash
python3 -m pytest -q
cd frontend && npm test
```

The backend test suite covers SOP schema, state machine (hit-frame
confirmation, strict order, timeout transitions), rule engine, concurrency-safe
alert management, detector and model activation, SOP management, training, LSTM
classification, camera/SOP bindings, RTSP reconnect, live temporal inference,
per-camera isolation, runtime metrics, durable outbox delivery, dead-letter
replay, JWT revocation, media tickets, administrator bootstrap and hash
recovery, migrations, WebSocket transport, container configuration, security
regressions, and API endpoints.

### Vendor RTSP Presets

Instead of a raw RTSP URL, use a vendor URI:

| Vendor | URI example |
|--------|-------------|
| Hikvision | `hikvision://user:pass@host:554/1/main` |
| Dahua | `dahua://user:pass@host/1/sub` |
| Hikrobot | `hikrobot://user:pass@host/1/main` |

The path is `/channel[/profile]`; the profile is `main` (default) or `sub`.
Hikvision/Hikrobot expand to `/Streaming/Channels/{channel}0{1|2}`; Dahua
expands to `/cam/realmonitor?channel={channel}&subtype={0|1}`. Credentials
are redacted from logs and API labels. Set `SOP_CAMERA_RTSP_TRANSPORT=tcp`
(recommended on factory networks) and
`SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS` to bound stream opens. Vendor URIs
also work in `SOP_CAMERA_DEVICES`, e.g. `0,hikvision://user:pass@host/1/sub`.

Hikrobot models vary by firmware; the default path is Hikvision-compatible
and should be verified against the actual camera before deployment.

## Recorded LSTM Training

Training sessions capture the fused YOLO + hand feature vector per frame. After
recording and analyzing a session you can export it as `.npz` or train the
temporal LSTM directly with a held-out validation split:

```bash
curl -fsS -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/training/lstm/session-dataset?timesteps=16&stride=8" \
  -o lstm_dataset.npz
curl -fsS -X POST -H "Authorization: Bearer $TOKEN" \
  -F "timesteps=16" -F "epochs=30" -F "hidden_size=128" \
  "http://127.0.0.1:8000/api/training/lstm/train-session"
```

External labeled datasets (`.npz` with `X`/`y`) can be uploaded to
`POST /api/training/lstm/train-dataset`; see
[Real-Data LSTM Training](docs/training/lstm-dataset.md) for the format,
validation split, and returned metrics.

## Runtime Metrics and Benchmark

`GET /health` reports camera count, average inference throughput, uptime,
per-camera inference latency, reconnect count, SOP event counts, and
per-sink queue/delivery/dead-letter metrics.

Run a reproducible benchmark on a recorded video:

```bash
python3 scripts/benchmark.py sample.mp4 \
  --model models/yolo26n.pt \
  --sample-fps 2 \
  --max-frames 500 \
  --output benchmark.json
```

The JSON result includes processed FPS, wall time, detection totals,
latency mean/p50/p95/max, and a `runtime` block identifying the backend,
provider, and device so PyTorch and ONNX reports are directly comparable.

### ONNX Deployment (no PyTorch)

Export a model and its class-name sidecar:

```bash
python3 scripts/export_onnx.py models/yolo26n.pt --output models/yolo26n.onnx
```

Install the ONNX-only dependency set and switch the backend:

```bash
pip install -r requirements-onnx.txt
export SOP_INFERENCE_BACKEND=onnx
export SOP_ALLOW_MOCK_INFERENCE=false
```

Strict mode also requires the class-name sidecar: a missing or malformed
sidecar raises instead of silently producing numeric class names (which would
prevent every SOP rule from matching).

Benchmark both runtimes on the same video:

```bash
python3 scripts/benchmark.py sample.mp4 --backend torch --output torch.json
python3 scripts/benchmark.py sample.mp4 --backend onnx --output onnx.json
```

Or run a repeatable suite (torch / ONNX / RKNN / TensorRT) from a manifest:

```bash
python3 scripts/benchmark_suite.py benchmarks/suite.example.json \
  --output edge-comparison.json
```

The suite report includes a model-card block (model, dataset, hardware) so a
published comparison states exactly what was measured.

Hand-landmark gestures, LSTM training, and the temporal model require
`requirements.txt` (PyTorch). When no temporal model is configured, the app
starts without importing torch.

For measured CPU throughput/latency, a full local or Docker launch, `/health`
output, and known limitations, see the
[ONNX Runtime CPU deployment guide](docs/deployment/onnx-cpu.md).

### Edge Backends (RKNN / TensorRT)

`SOP_INFERENCE_BACKEND=rknn` and `tensorrt` are available behind the same
detector interface. RKNN reuses the ONNX preprocessing/decoding over
`rknnlite`; TensorRT ships as a contract/skeleton until a CUDA host adapter is
implemented. See [Edge Inference](docs/deployment/edge-rknn-tensorrt.md) for
export steps and the hardware acceptance checklist.

## PLC / OPC UA / Modbus Bridge

The optional `bridge/` service consumes `sop_event` envelopes from MQTT,
writes a status code to an OPC UA node or Modbus holding register, waits for a
PLC acknowledgement, and posts the result back to the monitor:

| Status | Code |
|--------|------|
| detected | 0 |
| completed | 1 |
| timeout | 2 |
| error | 3 |
| skipped | 4 |

Flow:

```
monitor → MQTT (SOP_MQTT_BROKER) → bridge → PLC tag
                                      ↓
                              ack tag polled
                                      ↓
                 POST /api/integrations/acks (device token or JWT)
```

Run it:

```bash
cp bridge/config.example.yaml bridge/config.yaml
# edit OPC UA nodes / Modbus registers and the mappings
export BRIDGE_ACK_TOKEN=device-secret
export SOP_INTEGRATION_ACK_TOKEN=device-secret   # on the monitor service
python -m bridge.main
```

With Docker: enable `SOP_MQTT_BROKER=sop-broker` (or an external broker address)
in `.env`, then run `docker compose --profile bridge up`. The Bridge mounts
`bridge/config.example.yaml` read-only by default; override its MQTT
credentials, OPC UA endpoint/nodes, or Modbus host/registers with the
`BRIDGE_*` environment variables listed in `.env.example`. Only this profile
starts the bundled `sop-broker`; the default stack creates no implicit MQTT
sink and reports `unconfigured` when no sink is configured. Production
Compose passes documented runtime variables that are not pinned by
`environment` through `env_file: .env` and persists bindings, dead letters, datasets, and trained models in the
`sop-definitions`, `sop-screenshots`, `sop-runtime`, `sop-datasets`, and
`sop-trained-models` named volumes (plus `bridge-state` for Bridge dedup state).
The application and Bridge images run as non-root UID 10001. Back up those
volumes before recreating containers or upgrading images; those paths are fixed by Compose
(edit Compose or run the app directly to change them, and manage SOP files via the editor/API or `docker compose cp`). Each event is written once:
the bridge deduplicates by `event_id`, tracks pending acks, and posts
`acked` or `timeout` exactly once; write failures after retries are reported
as `failed`. If the PLC keeps its ack tag at `1` until the next event, set
`ack_mode: edge` on the mapping so the bridge clears the tag before writing a
new status.
ACKs are a passive per-`(event_id, sink)` ledger with forward-only transitions
(pending → timeout/failed → acked). Outbox `delivered` means the sink call
succeeded (MQTT QoS 1 waits for publish acknowledgement); it is not proof that
the PLC executed the action.
Bridge sends an authenticated heartbeat to `/api/integrations/bridge/heartbeat`
every 10 seconds. `/health.integrations` reports `sink_configured`,
`bridge_required`, `bridge_consumer_alive`, `degraded_reasons`, and
`plc_ack_counts` separately. An MQTT sink with no live Bridge is `degraded`;
no sinks is `unconfigured`.

The bridge persists pending writes and completed event IDs in
`BRIDGE_STATE_PATH` (default `bridge/bridge-state.db`). Keep this file on
durable storage. MQTT uses the stable `client_id` and
`clean_session: false` settings from `bridge/config.yaml`.

**Safety:** this bridge is not a safety-rated interlock. Validate tag
mapping, ack semantics, and failure behavior for the specific plant before
connecting any machine actuator.

## Users, Roles, and Audit

Three roles are enforced centrally:

| Capability | viewer | operator | admin |
|------------|--------|----------|-------|
| Read dashboard, SOPs, history, stats | yes | yes | yes |
| SOP create/delete, monitor control, training, labeling | no | yes | yes |
| Alert rules, camera bindings, user management, audit | no | no | yes |

Admin user management:

```bash
GET  /api/auth/users
POST /api/auth/users              {"username": "...", "password": "...", "role": "viewer"}
PATCH /api/auth/users/{id}        {"role": "operator", "is_active": true}
```

Deactivated users cannot log in, and existing tokens are rejected. WebSocket
connections also re-check the user record.

Every sensitive action (login, SOP/binding/alert-rule changes, user changes,
acks, dead-letter operations) is written to `audit_events` with the actor,
before/after payload, IP/user-agent, and a SHA-256 hash chain:

```bash
GET /api/audit/?action=sop.create&limit=50   # admin
GET /api/audit/verify                        # {"valid": true}
```

On SQLite, triggers reject `UPDATE` and `DELETE` on `audit_events`. On
PostgreSQL, run the application with a database role that only has
`INSERT`/`SELECT` on this table (see deployment notes).

### PostgreSQL

Set `SOP_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/sop` and
install the dependencies from `requirements.txt`. Apply the schema with
Alembic before starting production instances:

```bash
alembic upgrade head
```

The migration chain creates users, operation records, integration acks, media
tickets, outbox events, audit events, and append-only audit triggers. SQLite
still creates missing pilot tables at startup. PostgreSQL never uses
`create_all`; startup fails unless `alembic_version` exactly matches the
single current head.

Multi-worker or multi-instance deployments must set a stable
`SOP_SECRET_KEY`; otherwise each process generates its own key and tokens are
rejected across workers. For an existing SQLite pilot, follow the
[SQLite → PostgreSQL migration guide](docs/deployment/postgres-migration.md). See [Backup and Restore](docs/deployment/backup-restore.md) for database and runtime file backups, restore drills, and retention settings.

## Default Account

Admin account is created on first launch only when
`SOP_INITIAL_ADMIN_PASSWORD` is configured. Production startup fails if the
password is missing. The account must change its password before other APIs
are available.

| Username | Password | Role |
|----------|----------|------|
| admin | configured `SOP_INITIAL_ADMIN_PASSWORD` | admin |

**Demo only:** `SOP_DEMO_MODE=true` permits `admin/admin123` for local
demonstrations, and the first login still forces a password change. Never
enable demo mode in production. Set `SOP_SECRET_KEY` to a stable random value
for persistent or multi-worker deployments.

If an upgrade detects a legacy `admin` hash that still accepts `admin123`, the
account is disabled. Configure `SOP_ADMIN_RECOVERY_PASSWORD` to recover it;
the recovery password must be changed again on first login. Administrators
whose stored bcrypt hash cannot be parsed are also disabled and require the
same recovery password; startup fails if no usable active administrator
remains. Follow the
[administrator recovery runbook](docs/deployment/admin-recovery.md) for
secret provisioning, recovery, rotation, and cleanup.

## Data Flow

```
Camera(s) → CameraSource → CameraCapture (thread) → ImagePreprocessor → YOLO26 Detector
                                                          ↓
                                                   MediaPipe HandExtractor
                                                          ↓
                                                   FeatureFusion (YOLO + hand)
                                                          ↓
                                                   LSTM MultiScaleVoter (optional)
                                                          ↓
                                                   RuleEngine.evaluate()
                                                          ↓
                                                   StateMachineEngine.process_event()
                                                          ↓
                                        ┌─────────────────┼─────────────────┐
                                   AlertManager      DB Record (SQLite)    WebSocket → Frontend
                                        ↓                   ↓                    ↓
                                  Timeout Sweep      Webhook / MQTT       Runtime Metrics
```

## Backend Architecture

### Modules

- **camera/** — Camera capture (OpenCV thread), multi-camera manager, preprocessing
- **inference/** — YOLO26 detection (YOLOv8 compatible), MediaPipe hand extraction, feature fusion, LSTM classifier, mock data generation
- **extractor/** — Detection→SOP event mapping via rule engine
- **sop/** — SOP YAML CRUD, state machine with hit-frame confirmation
- **alert/** — Alert deduplication, escalation, rule-based management
- **observability/** — Runtime latency, throughput, reconnect, and event metrics
- **evaluation/** — Recorded-video benchmark pipeline
- **integrations/** — Signed webhook and MQTT event delivery
- **training/** — Training recording sessions, step auto-recognition
- **api/** — REST API routes (auth, SOP, monitor, video, training, YOLO labeling)
- **models/** — SQLite database, ORM models (User, OperationRecord)

## Frontend Architecture

- **Vue 3 Composition API** with **Pinia** state management
- **Vite** build tool with **TailwindCSS** styling
- **ECharts** for data visualization
- **WebSocket** for real-time updates with auto-reconnect
- **Web Audio API** for alert sound notifications

## Key Design Patterns

1. **Mock Degradation** — YOLO detector, hand extractor, and gesture classifier have graceful mock fallback for development without GPU or camera
2. **Category Mapping Layer** — SOP semantic names (board, tool, solder) → configurable COCO detectable class mapping
3. **Hit-Frame Confirmation** — Requires `confirm_frames` (default 3) consecutive detections to advance steps, preventing false triggers
4. **Strict Order Mode** — `strict_order` is enabled by default and rejects non-current step events; compliance deployments should keep it enabled
5. **Per-Camera Isolation** — Each camera owns its detector, SOP state, alerts, screenshots, records, and WebSocket events
6. **Feature Fusion** — YOLO features (80 classes × count+confidence = 160-dim) + MediaPipe hand landmarks (126-dim) = 286-dim fusion vector
7. **Dual Delivery** — FastAPI serves both REST API and built Vue SPA (catch-all route)
8. **Runtime Supervision** — Background timeout sweeps create terminal events without blocking camera inference
9. **Fault-Isolated Integrations** — Webhook/MQTT delivery failures are counted and never propagate into monitoring

## Extending

Detector backends, temporal voters, event sinks, camera schemes, and SOP rule
fields are documented contracts. See [Plugin SDK](docs/plugin-sdk.md) for the
interfaces, registration points, and compatibility rules.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

- [Fork adaptation guide](docs/fork-adaptation.md)
- [.NET 8 / C# HTTP and WebSocket integration](docs/integrations/dotnet-http-websocket.md)
- [Webhook HMAC-SHA256 receiver example](docs/integrations/webhook-hmac-receiver.md)
- [ONNX Runtime CPU deployment guide](docs/deployment/onnx-cpu.md)
- [SOP templates and scenario notes](docs/sop-templates.md)
- [Third-party components and model notices](docs/third-party-notices.md)
- [Adoption metrics and review baseline](docs/operations/adoption-metrics.md)
- [Release checklist](docs/operations/release-checklist.md)
- [Share a deployment report](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
- [Request a feature](https://github.com/MacTian/AI-SOP/issues/new?template=feature-request.yml)
- [Report a bug](https://github.com/MacTian/AI-SOP/issues/new?template=bug-report.yml)
- [Report a security issue privately](SECURITY.md)
- [Try the offline demo](README.md#option-1-3-minute-offline-demo)

Issues, feature requests, SOP examples, deployment notes, and pull requests are welcome.

- **Star this repository** if it gives you a useful starting point: [Star AI SOP Monitor](https://github.com/MacTian/AI-SOP/stargazers)
- **Fork it** to adapt the workflow to your own process: [Fork on GitHub](https://github.com/MacTian/AI-SOP/forks)
- **Share an issue** for bugs, model support, or integration ideas: [Open an issue](https://github.com/MacTian/AI-SOP/issues)

## License

This project is licensed under the [MIT License](LICENSE).

---

**Documentation:** [中文版](README_zh.md) | [English Version](README.md)

If this project saves you time, a star helps more builders find it.
