"""Dead-letter inspection and integration acknowledgement API."""

from datetime import datetime, timezone
from typing import Literal
import hmac
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.auth import (
    _get_user_from_token,
    enforce_access,
    oauth2_optional,
)
from backend.audit import record_audit
from backend.config import settings
from backend.models.database import get_db
from backend.models.integration_ack import IntegrationAck
from backend.models.bridge_consumer import BridgeConsumer
from backend.models.user import User

router = APIRouter(prefix="/api/integrations", tags=["Integrations"])

_dispatcher = None
_store = None


def set_dependencies(dispatcher, store) -> None:
    global _dispatcher, _store
    _dispatcher = dispatcher
    _store = store


def require_ack_auth(
    x_ack_token: str | None = Header(
        default=None, alias="X-AI-SOP-Ack-Token"
    ),
    bearer_token: str | None = Depends(oauth2_optional),
    db: Session = Depends(get_db),
):
    """Allow a device token or a normal JWT for acknowledgement posts."""
    expected = settings.integration_ack_token
    if expected and x_ack_token and hmac.compare_digest(x_ack_token, expected):
        return "device"

    if not bearer_token:
        raise HTTPException(
            status_code=401,
            detail="Missing token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = _get_user_from_token(bearer_token, db)
    if user.role not in {"admin", "operator"}:
        raise HTTPException(
            status_code=403, detail="Insufficient role"
        )
    return user


class AckRequest(BaseModel):
    event_id: str = Field(min_length=1)
    sink: str = Field(min_length=1)
    status: Literal["pending", "acked", "timeout", "failed"] = "acked"
    detail: dict = Field(default_factory=dict)


class BridgeHeartbeatRequest(BaseModel):
    consumer_id: str = Field(default="ai-sop-bridge", min_length=1, max_length=128)
    role: Literal["sop_event"] = "sop_event"
    mqtt_topic: str = ""
    mappings: int = Field(default=0, ge=0)
    detail: dict = Field(default_factory=dict)


@router.post("/bridge/heartbeat")
def bridge_heartbeat(
    request: BridgeHeartbeatRequest,
    db: Session = Depends(get_db),
    _auth=Depends(require_ack_auth),
):
    now = time.time()
    row = db.get(BridgeConsumer, request.consumer_id)
    if row is None:
        row = BridgeConsumer(consumer_id=request.consumer_id)
        db.add(row)
    row.last_seen_epoch = now
    row.info = {
        "role": request.role,
        "mqtt_topic": request.mqtt_topic,
        "mappings": request.mappings,
        "detail": request.detail,
    }
    db.commit()
    return {
        "status": "ok",
        "consumer_id": request.consumer_id,
        "heartbeat_interval_seconds": 10,
        "stale_after_seconds": 30,
    }


def _ack_dict(ack: IntegrationAck) -> dict:
    return {
        "id": ack.id,
        "event_id": ack.event_id,
        "sink": ack.sink,
        "status": ack.status,
        "detail": ack.detail or {},
        "created_at": ack.created_at.isoformat() if ack.created_at else None,
        "acked_at": ack.acked_at.isoformat() if ack.acked_at else None,
    }


@router.get(
    "/dead-letters", dependencies=[Depends(enforce_access)]
)
async def list_dead_letters(limit: int = 100):
    if _store is None:
        return {"dead_letters": []}
    return {
        "dead_letters": [
            record.model_dump(mode="json")
            for record in _store.list_records(limit=limit)
        ]
    }


@router.post(
    "/dead-letters/{record_id}/replay",
    dependencies=[Depends(enforce_access)],
)
async def replay_dead_letter(
    record_id: str,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    if _dispatcher is None or _store is None:
        raise HTTPException(status_code=503, detail="Integrations not initialized")
    record = _store.get(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Dead letter not found")
    if not _dispatcher.replay(
        record.sink_name,
        record.event_type,
        record.payload,
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Sink '{record.sink_name}' is unavailable or full",
        )
    record_audit(
        db,
        actor=current_user.username,
        action="dead_letter.replay",
        target=record.id,
        detail={"sink": record.sink_name},
        request=request,
    )
    db.commit()
    return {"status": "queued", "id": record.id, "sink": record.sink_name}


@router.delete(
    "/dead-letters/{record_id}",
    dependencies=[Depends(enforce_access)],
)
async def delete_dead_letter(
    record_id: str,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    if _store is None:
        raise HTTPException(status_code=503, detail="Integrations not initialized")
    if not _store.delete(record_id):
        raise HTTPException(status_code=404, detail="Dead letter not found")
    record_audit(
        db,
        actor=current_user.username,
        action="dead_letter.delete",
        target=record_id,
        request=request,
    )
    db.commit()
    return {"status": "deleted", "id": record_id}


@router.post("/acks")
def record_ack(
    request: AckRequest,
    db: Session = Depends(get_db),
    _auth=Depends(require_ack_auth),
):
    existing = (
        db.query(IntegrationAck)
        .filter(
            IntegrationAck.event_id == request.event_id,
            IntegrationAck.sink == request.sink,
        )
        .first()
    )
    actor = (
        _auth.username if isinstance(_auth, User) else str(_auth)
    )

    if existing is not None:
        return _merge_existing_ack(db, existing, request, actor)

    acked_at = (
        datetime.now(timezone.utc) if request.status == "acked" else None
    )
    ack = IntegrationAck(
        event_id=request.event_id,
        sink=request.sink,
        status=request.status,
        detail=request.detail,
        acked_at=acked_at,
    )
    db.add(ack)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(IntegrationAck)
            .filter(
                IntegrationAck.event_id == request.event_id,
                IntegrationAck.sink == request.sink,
            )
            .first()
        )
        if existing is None:
            raise HTTPException(
                status_code=409,
                detail="Concurrent acknowledgement conflict",
            )
        return _merge_existing_ack(db, existing, request, actor)
    record_audit(
        db,
        actor=actor,
        action="integration.ack",
        target=request.event_id,
        after=_ack_dict(ack),
    )
    db.commit()
    db.refresh(ack)
    return _ack_dict(ack)


def _merge_existing_ack(db, existing, request, actor):
    """Apply an idempotent ack update to an existing row."""
    allowed = {
        "pending": {"pending", "acked", "timeout", "failed"},
        "timeout": {"timeout", "acked"},
        "failed": {"failed", "acked"},
        "acked": {"acked"},
    }
    if request.status not in allowed.get(existing.status, set()):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Invalid ack transition for {request.sink}: "
                f"{existing.status} -> {request.status}"
            ),
        )
    changed = request.status != existing.status
    detail_changed = bool(
        request.detail and request.detail != (existing.detail or {})
    )
    if changed or detail_changed:
        existing.status = request.status
        if request.detail:
            existing.detail = request.detail
        if request.status == "acked" and existing.acked_at is None:
            existing.acked_at = datetime.now(timezone.utc)
        record_audit(
            db,
            actor=actor,
            action="integration.ack",
            target=request.event_id,
            after=_ack_dict(existing),
        )
        db.commit()
        db.refresh(existing)
    return _ack_dict(existing)


@router.get("/acks", dependencies=[Depends(enforce_access)])
def list_acks(
    limit: int = Query(default=100, ge=1, le=1000),
    status: str | None = None,
    event_id: str | None = None,
    sink: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(IntegrationAck)
    if status:
        query = query.filter(IntegrationAck.status == status)
    if event_id:
        query = query.filter(IntegrationAck.event_id == event_id)
    if sink:
        query = query.filter(IntegrationAck.sink == sink)
    acks = (
        query.order_by(IntegrationAck.id.desc())
        .limit(limit)
        .all()
    )
    return {"acks": [_ack_dict(ack) for ack in acks]}
