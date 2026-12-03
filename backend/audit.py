"""Append-only audit logging with a SHA-256 hash chain."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.audit import AuditEvent

_AUDIT_LOCK = threading.Lock()
_MAX_APPEND_ATTEMPTS = 5


def _canonical(payload: dict) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")


def _request_metadata(request) -> tuple[str, str]:
    if request is None:
        return "", ""
    client = getattr(request, "client", None)
    ip = getattr(client, "host", "") if client else ""
    user_agent = ""
    headers = getattr(request, "headers", None)
    if headers is not None:
        user_agent = headers.get("user-agent", "")
    return ip, user_agent


def record_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    target: str = "",
    before: dict | None = None,
    after: dict | None = None,
    detail: dict | None = None,
    request=None,
) -> AuditEvent:
    """Add an audit row to the caller's transaction (does not commit)."""
    occurred_at = datetime.now(timezone.utc)
    ip, user_agent = _request_metadata(request)
    payload = {
        "actor": actor,
        "action": action,
        "target": target,
        "before": before,
        "after": after,
        "detail": detail or {},
        "ip": ip,
        "user_agent": user_agent,
        "occurred_at": occurred_at.isoformat(),
    }

    # Serialize the read-tip + append step. The unique prev_hash index also
    # protects against a second process racing on the same chain tip; the
    # savepoint lets us retry without discarding the caller's transaction.
    with _AUDIT_LOCK:
        for _ in range(_MAX_APPEND_ATTEMPTS):
            try:
                with db.begin_nested():
                    last = (
                        db.query(AuditEvent)
                        .order_by(AuditEvent.id.desc())
                        .first()
                    )
                    prev_hash = last.hash if last else ""
                    digest = hashlib.sha256(
                        prev_hash.encode("utf-8") + _canonical(payload)
                    ).hexdigest()
                    event = AuditEvent(
                        actor=actor,
                        action=action,
                        target=target,
                        payload=payload,
                        ip=ip,
                        user_agent=user_agent,
                        occurred_at=occurred_at,
                        prev_hash=prev_hash,
                        hash=digest,
                    )
                    db.add(event)
                    db.flush()
                return event
            except IntegrityError:
                continue

    raise RuntimeError("Could not append audit event after retries")


def verify_audit_chain(db: Session) -> bool:
    """Return True when every row links to its predecessor and hash matches."""
    previous = ""
    events = db.query(AuditEvent).order_by(AuditEvent.id.asc()).all()
    for event in events:
        expected = hashlib.sha256(
            previous.encode("utf-8") + _canonical(event.payload or {})
        ).hexdigest()
        if event.prev_hash != previous or event.hash != expected:
            return False
        previous = event.hash
    return True
