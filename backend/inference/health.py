"""Inference backend health synthesis."""

from __future__ import annotations


def build_inference_health(
    detectors: list,
    config,
    *,
    camera_enabled: bool,
    inference_running: bool,
) -> dict:
    backend = str(getattr(config, "inference_backend", "torch"))
    provider = str(getattr(config, "inference_provider", ""))
    strict = bool(getattr(config, "inference_strict", True))
    allow_mock = bool(getattr(config, "allow_mock_inference", False))
    reasons = [
        str(detector.degradation_reason)
        for detector in detectors
        if getattr(detector, "degradation_reason", None)
    ]
    is_mock = any(
        bool(getattr(detector, "is_mock", False))
        for detector in detectors
    )

    if not camera_enabled:
        status = "ok"
        mode = "disabled"
    elif not inference_running or not detectors:
        status = "failed"
        mode = "failed"
        reasons.append("inference runtime is not running")
    elif is_mock:
        status = "degraded" if allow_mock else "failed"
        mode = "mock"
    elif reasons:
        status = "degraded"
        mode = "degraded"
    else:
        status = "ok"
        mode = "ready"

    return {
        "status": status,
        "mode": mode,
        "backend": backend,
        "provider": provider,
        "strict": strict,
        "allow_mock": allow_mock,
        "mock": is_mock,
        "reason": "; ".join(dict.fromkeys(reasons)) or None,
    }
