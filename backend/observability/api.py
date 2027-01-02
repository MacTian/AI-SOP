"""Prometheus text exposition for runtime metrics."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, HTTPException

from backend.config import settings
from backend.observability.metrics import metrics
from backend.version import __version__

router = APIRouter(tags=["Observability"])


def _escape_label(value) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace('"', '\\"')
    )


def _sample(name: str, labels: dict, value) -> str:
    label_text = ",".join(
        f'{key}="{_escape_label(val)}"'
        for key, val in labels.items()
    )
    if label_text:
        return f"{name}{{{label_text}}} {value}"
    return f"{name} {value}"


def render_prometheus(snapshot: dict) -> str:
    """Render a MetricsRegistry snapshot in Prometheus text format."""
    lines: list[str] = []

    def metric(name: str, help_text: str, metric_type: str, samples: list[str]):
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} {metric_type}")
        lines.extend(samples)

    metric(
        "ai_sop_uptime_seconds",
        "Process uptime in seconds.",
        "gauge",
        [_sample("ai_sop_uptime_seconds", {}, snapshot["uptime_seconds"])],
    )
    metric(
        "ai_sop_info",
        "Build and runtime information.",
        "gauge",
        [_sample("ai_sop_info", {"version": __version__}, 1)],
    )
    metric(
        "ai_sop_frames_captured_total",
        "Captured frames per camera.",
        "counter",
        [
            _sample(
                "ai_sop_frames_captured_total",
                {"camera": camera_id},
                camera["frames_captured"],
            )
            for camera_id, camera in snapshot["cameras"].items()
        ],
    )
    metric(
        "ai_sop_inference_total",
        "Inference runs per camera.",
        "counter",
        [
            _sample(
                "ai_sop_inference_total",
                {"camera": camera_id},
                camera["inference_count"],
            )
            for camera_id, camera in snapshot["cameras"].items()
        ],
    )
    metric(
        "ai_sop_camera_reconnects_total",
        "Camera reconnect attempts per camera.",
        "counter",
        [
            _sample(
                "ai_sop_camera_reconnects_total",
                {"camera": camera_id},
                camera["reconnects"],
            )
            for camera_id, camera in snapshot["cameras"].items()
        ],
    )
    metric(
        "ai_sop_inference_latency_ms",
        "Inference latency percentiles per camera.",
        "gauge",
        [
            _sample(
                "ai_sop_inference_latency_ms",
                {"camera": camera_id, "quantile": quantile},
                camera["latency_ms"][quantile],
            )
            for camera_id, camera in snapshot["cameras"].items()
            for quantile in ("avg", "p50", "p95", "max")
        ],
    )
    event_samples = [
        _sample(
            "ai_sop_events_total",
            {"camera": camera_id, "status": status},
            count,
        )
        for camera_id, camera in snapshot["cameras"].items()
        for status, count in camera["events_by_status"].items()
    ]
    metric(
        "ai_sop_events_total",
        "SOP state events per camera and status.",
        "counter",
        event_samples,
    )
    return "\n".join(lines) + "\n"


def _verify_metrics_access(
    authorization: str | None,
    x_metrics_token: str | None,
) -> None:
    expected = settings.metrics_token
    if not expected:
        return
    supplied = x_metrics_token
    if not supplied and authorization and authorization.lower().startswith(
        "bearer "
    ):
        supplied = authorization[7:].strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="Metrics token required",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get("/metrics", include_in_schema=False)
def prometheus_metrics(
    authorization: str | None = Header(default=None),
    x_metrics_token: str | None = Header(
        default=None, alias="X-Metrics-Token"
    ),
):
    _verify_metrics_access(authorization, x_metrics_token)
    from fastapi.responses import Response

    return Response(
        content=render_prometheus(metrics.snapshot()),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
