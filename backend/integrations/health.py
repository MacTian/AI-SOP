"""Layered integration health without claiming end-to-end PLC execution."""

from __future__ import annotations


def build_integration_health(
    dispatcher_status: dict,
    outbox_status: dict,
    *,
    bridge_required: bool,
    bridge_last_seen_epoch: float | None,
    now: float,
    heartbeat_timeout: float,
    ack_counts: dict[str, int] | None = None,
) -> dict:
    sink_names = list(dispatcher_status.get("sink_names") or [])
    configured = bool(dispatcher_status.get("configured"))
    bridge_alive = bool(
        bridge_last_seen_epoch is not None
        and now - bridge_last_seen_epoch <= max(heartbeat_timeout, 0.0)
    )
    reasons: list[str] = []
    if configured:
        if dispatcher_status.get("failure_count", 0) or dispatcher_status.get("dropped", 0):
            reasons.append("sink_failures_or_drops")
        if outbox_status.get("dead", 0) or outbox_status.get("store_failures", 0):
            reasons.append("outbox_dead_or_store_failures")
        if outbox_status.get("dead_letter_store_failures", 0):
            reasons.append("dead_letter_store_failures")
        if bridge_required and not bridge_alive:
            reasons.append("bridge_consumer_offline")
    if not configured:
        status = "unconfigured"
    elif reasons:
        status = "degraded"
    else:
        status = "ok"
    return {
        **dispatcher_status,
        "status": status,
        "sink_configured": configured,
        "bridge_required": bool(bridge_required),
        "bridge_consumer_alive": bridge_alive,
        "bridge_last_seen_epoch": bridge_last_seen_epoch,
        "plc_ack_counts": dict(ack_counts or {}),
        "degraded_reasons": reasons,
    }
