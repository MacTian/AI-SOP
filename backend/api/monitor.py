"""Monitoring data API endpoints."""

import csv
import io
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models.database import SessionLocal, get_db
from backend.models.record import OperationRecord
from backend.api.auth import enforce_access

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/monitor", tags=["Monitor"], dependencies=[Depends(enforce_access)])

# These will be set by main.py after engine initialization
_state_machine = None
_alert_manager = None
_inference_engine = None
_rule_engine = None
_sop_manager = None

# Cache latest detection candidates per camera
_latest_candidates: dict[str, list[dict]] = {}
_latest_temporal: dict[str, dict] = {}


def set_state_machine(sm):
    global _state_machine
    _state_machine = sm


def set_alert_manager(am):
    global _alert_manager
    _alert_manager = am


def set_inference_engine(engine):
    global _inference_engine
    _inference_engine = engine


def set_rule_engine(re):
    global _rule_engine
    _rule_engine = re


def set_sop_manager(sm):
    global _sop_manager
    _sop_manager = sm


def update_candidates(candidates: list[dict], camera_id: str = "default"):
    """Called from the detection pipeline to update latest candidates."""
    camera_id = str(camera_id)
    _latest_candidates[camera_id] = [
        {**candidate, "camera_id": camera_id}
        for candidate in candidates
    ]


def update_temporal_prediction(camera_id: str, prediction: dict):
    _latest_temporal[str(camera_id)] = prediction


@router.get("/status")
async def get_status(camera_id: str | None = None):
    """Get current monitoring status of all active SOPs."""
    if _state_machine is None:
        return {"active_sops": [], "message": "Monitor not initialized"}
    return {"active_sops": _state_machine.get_all_states(camera_id=camera_id)}


@router.post("/start/{sop_id}")
async def start_sop(sop_id: str, camera_id: str = "default"):
    """Start a monitoring instance for an SOP definition.

    This is what brings a SOP to life: only a started instance tracks step
    progress, produces timeout events and screenshots, and shows up in
    `/api/monitor/status`.
    """
    if _state_machine is None or _sop_manager is None:
        raise HTTPException(status_code=503, detail="Monitor not initialized")

    if _state_machine.get_instance(sop_id, camera_id=camera_id) is not None:
        raise HTTPException(
            status_code=409, detail=f"SOP '{sop_id}' is already running"
        )

    try:
        definition = _sop_manager.load(sop_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"SOP '{sop_id}' not found")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not definition.steps:
        raise HTTPException(
            status_code=400, detail=f"SOP '{sop_id}' has no steps to monitor"
        )

    instance = _state_machine.start_sop(definition, camera_id=camera_id)
    state = instance.get_state_dict()
    await _broadcast_state(sop_id, state, camera_id)
    return {"status": "started", **state}


@router.post("/stop/{sop_id}")
async def stop_sop(sop_id: str, camera_id: str | None = None):
    """Stop a running SOP monitoring instance."""
    if _state_machine is None:
        raise HTTPException(status_code=503, detail="Monitor not initialized")

    instances = _state_machine.get_all_states(camera_id=camera_id)
    if not any(state["sop_id"] == sop_id for state in instances):
        raise HTTPException(
            status_code=404, detail=f"No active instance for SOP '{sop_id}'"
        )

    _state_machine.stop_sop(sop_id, camera_id=camera_id)
    await _broadcast_state(sop_id, None, camera_id or "*")
    return {"status": "stopped", "sop_id": sop_id, "camera_id": camera_id}


async def _broadcast_state(
    sop_id: str,
    state: dict | None,
    camera_id: str = "default",
):
    """Tell connected clients that the set of active SOPs changed."""
    try:
        from backend.api.ws import broadcast_event

        await broadcast_event("sop_state", {
            "sop_id": sop_id,
            "camera_id": camera_id,
            "state": state,
        })
    except Exception as e:  # broadcasting must never break the request
        logger.debug(f"Failed to broadcast SOP state: {e}")


@router.get("/sop/{sop_id}/state")
async def get_sop_state(sop_id: str, camera_id: str = "default"):
    """Get state of a specific SOP instance."""
    if _state_machine is None:
        raise HTTPException(status_code=503, detail="Monitor not initialized")
    instance = _state_machine.get_instance(sop_id, camera_id=camera_id)
    if instance is None:
        raise HTTPException(status_code=404, detail=f"No active instance for SOP '{sop_id}'")
    return instance.get_state_dict()


@router.get("/alerts")
async def get_alerts(limit: int = 50):
    """Get recent alerts."""
    if _alert_manager is None:
        return {"alerts": []}
    return {"alerts": _alert_manager.get_recent_alerts(limit)}


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: str):
    """Acknowledge an alert."""
    if _alert_manager is None:
        raise HTTPException(status_code=503, detail="Alert manager not initialized")
    ok = _alert_manager.acknowledge(alert_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
    return {"status": "acknowledged", "alert_id": alert_id}


def _record_query(db: Session, sop_id: str | None, status: str | None):
    query = db.query(OperationRecord)
    if sop_id:
        query = query.filter(OperationRecord.sop_id == sop_id)
    if status:
        query = query.filter(OperationRecord.status == status)
    return query


def _record_dict(r: OperationRecord) -> dict:
    return {
        "id": r.id,
        "camera_id": r.camera_id,
        "sop_id": r.sop_id,
        "step_id": r.step_id,
        "step_name": r.step_name,
        "status": r.status,
        "confidence": r.confidence,
        "details": r.details,
        "screenshot_path": r.screenshot_path,
        "timestamp": r.timestamp.isoformat() if r.timestamp else None,
    }


@router.get("/records")
async def get_records(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    sop_id: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    """Query operation records with offset pagination."""
    query = _record_query(db, sop_id, status)
    total = query.count()
    records = (
        query.order_by(
            OperationRecord.timestamp.desc(),
            OperationRecord.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "records": [_record_dict(r) for r in records],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(records) < total,
    }


@router.get("/records/export")
def export_records(
    sop_id: str | None = None,
    status: str | None = None,
    limit: int = Query(default=10000, ge=1),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Stream operation records as CSV with explicit truncation metadata."""
    effective_limit = max(1, min(int(limit), int(settings.export_max_rows)))
    total = _record_query(db, sop_id, status).count()
    truncated = offset + effective_limit < total

    def generate_csv():
        session = SessionLocal()
        try:
            query = _record_query(session, sop_id, status).order_by(
                OperationRecord.timestamp.desc(),
                OperationRecord.id.desc(),
            )
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow([
                "ID", "Camera ID", "SOP ID", "Step ID", "Step Name",
                "Status", "Confidence", "Details", "Timestamp",
            ])
            count = 0
            for r in query.yield_per(500):
                if count >= offset:
                    writer.writerow([
                        r.id,
                        r.camera_id,
                        r.sop_id,
                        r.step_id,
                        r.step_name,
                        r.status,
                        f"{r.confidence:.3f}",
                        r.details or "",
                        r.timestamp.isoformat() if r.timestamp else "",
                    ])
                    if count - offset + 1 >= effective_limit:
                        count += 1
                        break
                count += 1
                if buffer.tell() >= 256 * 1024:
                    yield buffer.getvalue()
                    buffer.seek(0)
                    buffer.truncate(0)
            if buffer.tell() > 0:
                yield buffer.getvalue()
        finally:
            session.close()

    filename = f"records_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        generate_csv(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-Total": str(total),
            "X-Export-Limit": str(effective_limit),
            "X-Export-Offset": str(offset),
            "X-Export-Truncated": "true" if truncated else "false",
        },
    )


@router.get("/detection/candidates")
async def get_detection_candidates(camera_id: str | None = None):
    """Get top-3 candidate steps based on latest detection.

    Returns the best-matching SOP steps ranked by confidence,
    useful for showing what the system "thinks" is happening.
    """
    if camera_id is not None:
        return {"candidates": _latest_candidates.get(str(camera_id), [])[:3]}

    candidates = [
        candidate
        for camera_candidates in _latest_candidates.values()
        for candidate in camera_candidates
    ]
    candidates.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    return {"candidates": candidates[:3]}


@router.get("/detection/temporal")
async def get_temporal_predictions(camera_id: str | None = None):
    """Return the latest temporal-model prediction per camera."""
    if camera_id is not None:
        prediction = _latest_temporal.get(str(camera_id))
        return {"predictions": [prediction] if prediction else []}
    return {"predictions": list(_latest_temporal.values())}
