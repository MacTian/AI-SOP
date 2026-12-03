"""Audit trail read API (admin only)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.api.auth import require_role
from backend.audit import verify_audit_chain
from backend.models.audit import AuditEvent
from backend.models.database import get_db

router = APIRouter(
    prefix="/api/audit",
    tags=["Audit"],
    dependencies=[Depends(require_role("admin"))],
)


def _event_dict(event: AuditEvent) -> dict:
    return {
        "id": event.id,
        "actor": event.actor,
        "action": event.action,
        "target": event.target,
        "payload": event.payload or {},
        "ip": event.ip,
        "user_agent": event.user_agent,
        "occurred_at": (
            event.occurred_at.isoformat() if event.occurred_at else None
        ),
        "prev_hash": event.prev_hash,
        "hash": event.hash,
    }


@router.get("")
@router.get("/")
def list_events(
    limit: int = Query(default=100, ge=1, le=1000),
    action: str | None = None,
    actor: str | None = None,
    target: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(AuditEvent)
    if action:
        query = query.filter(AuditEvent.action == action)
    if actor:
        query = query.filter(AuditEvent.actor == actor)
    if target:
        query = query.filter(AuditEvent.target == target)
    events = query.order_by(AuditEvent.id.desc()).limit(limit).all()
    return {"events": [_event_dict(event) for event in events]}


@router.get("/verify")
def verify_chain(db: Session = Depends(get_db)):
    return {"valid": verify_audit_chain(db)}
