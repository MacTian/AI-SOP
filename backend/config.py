"""Application configuration using Pydantic Settings."""

import logging
import secrets
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Global application settings, loaded from env vars or .env file."""

    app_name: str = "AI SOP Monitor"
    environment: str = "development"  # production enables fail-closed checks
    debug: bool = False
    demo_mode: bool = False
    demo_repeat_sop: bool = False
    demo_repeat_delay_seconds: float = 3.0

    # Camera
    camera_enabled: bool = True
    camera_device: int | str = 0
    camera_devices: str = ""  # comma-separated device IDs for multi-camera, e.g. "0,1,2"
    camera_rtsp_transport: str = ""  # "", "tcp", or "udp"
    camera_rtsp_open_timeout_seconds: float = 10.0
    camera_fps: int = 15
    camera_width: int = 640
    camera_height: int = 480
    camera_read_failures_before_reconnect: int = 10
    camera_loop_file: bool = False
    camera_reconnect_initial_seconds: float = 1.0
    camera_reconnect_max_seconds: float = 30.0
    camera_start_timeout_seconds: float = 15.0
    camera_stop_wait_seconds: float = 12.0

    # Inference
    model_path: str = str(Path(__file__).parent.parent / "models" / "yolo26n.pt")
    confidence_threshold: float = 0.5
    inference_interval: float = 0.5  # seconds between inferences
    inference_backend: str = "torch"  # torch, onnx, rknn, tensorrt, or mock
    onnx_model_path: str = str(
        Path(__file__).parent.parent / "models" / "yolo26n.onnx"
    )
    onnx_class_names_path: str = ""  # defaults to <onnx_model_path>.names.json
    rknn_model_path: str = str(
        Path(__file__).parent.parent / "models" / "yolo26n.rknn"
    )
    tensorrt_engine_path: str = str(
        Path(__file__).parent.parent / "models" / "yolo26n.engine"
    )
    inference_provider: str = "CPUExecutionProvider"
    inference_device: str = ""  # torch device, e.g. "cpu", "cuda:0"; blank = auto
    inference_strict: bool = True
    allow_mock_inference: bool = False
    model_registry_path: str = str(
        Path(__file__).parent.parent / "models" / "trusted_models.json"
    )
    training_upload_max_bytes: int = 512 * 1024 * 1024
    training_zip_max_uncompressed_bytes: int = 8 * 1024 * 1024 * 1024
    training_zip_max_members: int = 20000
    training_zip_max_compression_ratio: float = 100.0
    training_zip_extract_timeout_seconds: float = 300.0
    training_min_free_bytes: int = 1024 * 1024 * 1024
    lstm_model_path: str = str(
        Path(__file__).parent / "inference" / "models" /
        "lstm_step_classifier.pt"
    )
    lstm_min_confidence: float = 0.5
    lstm_dataset_max_bytes: int = 64 * 1024 * 1024

    # SOP definitions directory
    sop_dir: str = str(Path(__file__).parent.parent / "sop_definitions")
    bindings_path: str = str(
        Path(__file__).parent.parent / "sop_bindings.yaml"
    )
    state_path: str = str(
        Path(__file__).parent.parent / "sop_state.json"
    )

    # Database
    database_url: str = "sqlite:///./sop_monitor.db"

    # Alert
    alert_cooldown: int = 30  # seconds between duplicate alerts

    # State machine
    default_confirm_frames: int = 3  # consecutive hits needed to confirm step
    strict_order: bool = True  # compliance default: reject out-of-order steps
    timeout_check_interval: float = 2.0  # seconds between timeout sweeps
    websocket_queue_size: int = 64
    websocket_send_timeout_seconds: float = 2.0
    websocket_broadcast_queue_size: int = 1000

    # CORS
    cors_origins: list[str] = [
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:8000", "http://127.0.0.1:8000",
    ]

    # Auth
    secret_key: str = "sop-monitor-secret-key-change-in-production"
    token_expire_minutes: int = 480  # 8 hours
    initial_admin_password: str = ""
    admin_recovery_password: str = ""
    password_min_length: int = 12
    media_ticket_ttl_seconds: int = 30
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    login_lockout_seconds: int = 900
    security_headers_enabled: bool = True

    # Upload and offline processing limits
    video_analysis_max_bytes: int = 512 * 1024 * 1024
    labeling_max_image_bytes: int = 20 * 1024 * 1024
    labeling_max_batch_files: int = 100

    # Data retention / disk hygiene
    retention_enabled: bool = True
    record_retention_days: int = 90
    screenshot_retention_days: int = 30
    retention_max_delete_per_run: int = 5000
    retention_check_interval_seconds: float = 3600.0
    disk_min_free_percent: float = 10.0

    # Observability
    metrics_token: str = ""
    log_json: bool = False
    access_log_enabled: bool = True
    export_max_rows: int = 100000

    # External event integration
    webhook_url: str = ""
    webhook_secret: str = ""
    mqtt_broker: str = ""
    mqtt_port: int = 1883
    mqtt_topic: str = "ai-sop/events"
    mqtt_username: str = ""
    mqtt_password: str = ""
    event_queue_size: int = 1000
    event_max_attempts: int = 3
    event_retry_base_seconds: float = 1.0
    event_retry_max_seconds: float = 30.0
    event_shutdown_flush_seconds: float = 5.0
    outbox_poll_interval_seconds: float = 0.2
    dead_letter_path: str = str(
        Path(__file__).parent.parent / "dead_letters.jsonl"
    )
    integration_ack_token: str = ""  # optional device token for POST /acks

    @field_validator("camera_rtsp_transport", mode="before")
    @classmethod
    def normalize_rtsp_transport(cls, value):
        """Accept only ffmpeg RTSP transports; blank/auto disables the option."""
        if isinstance(value, str):
            value = value.strip().lower()
            if value in {"", "auto", "none"}:
                return ""
            if value not in {"tcp", "udp"}:
                raise ValueError(
                    "camera_rtsp_transport must be '', 'tcp', or 'udp'"
                )
        return value

    @field_validator("camera_device", mode="before")
    @classmethod
    def normalize_camera_device(cls, value):
        """Treat an unset/blank env var as the default local camera index."""
        if isinstance(value, str):
            value = value.strip()
            return value or 0
        return value

    class Config:
        env_file = ".env"
        env_prefix = "SOP_"


settings = Settings()

# Fail closed in production when no stable JWT signing key is configured.
_DEFAULT_SECRET = "sop-monitor-secret-key-change-in-production"
if not settings.secret_key or settings.secret_key == _DEFAULT_SECRET:
    if settings.environment.strip().lower() in {"production", "prod"}:
        raise RuntimeError(
            "SOP_SECRET_KEY is required when SOP_ENVIRONMENT=production. "
            "Generate one with: openssl rand -hex 32"
        )
    settings.secret_key = secrets.token_hex(32)
    logger.warning(
        "JWT secret_key auto-generated for this session. "
        "Set SOP_SECRET_KEY env var for persistent deployments."
    )
