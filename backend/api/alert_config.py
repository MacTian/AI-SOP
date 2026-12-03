"""Alert configuration API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.alert.manager import AlertRule
from backend.api.auth import enforce_access
from backend.audit import record_audit
from backend.models.database import get_db
from backend.models.user import User

router = APIRouter(
    prefix="/api/alerts", tags=["Alerts"],
    dependencies=[Depends(enforce_access)],
)

# Will be set by main.py
_alert_manager = None


def set_alert_manager(am):
    global _alert_manager
    _alert_manager = am


class AlertRuleRequest(BaseModel):
    sop_id: str
    step_id: str
    level: str = "warning"
    escalation_count: int = 3
    cooldown: int = 0


@router.get("/rules")
async def get_rules():
    """Get all alert rules."""
    if _alert_manager is None:
        return {"rules": []}
    return {"rules": _alert_manager.get_rules()}


@router.post("/rules")
async def create_rule(
    req: AlertRuleRequest,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Create or update an alert rule."""
    if _alert_manager is None:
        raise HTTPException(status_code=503, detail="Alert manager not initialized")
    rule = AlertRule(
        sop_id=req.sop_id,
        step_id=req.step_id,
        level=req.level,
        escalation_count=req.escalation_count,
        cooldown=req.cooldown,
    )
    _alert_manager.add_rule(rule)
    record_audit(
        db,
        actor=current_user.username,
        action="alert_rule.create",
        target=f"{req.sop_id}/{req.step_id}",
        after=req.model_dump(),
        request=request,
    )
    db.commit()
    return {"status": "ok", "rule": req.model_dump()}


@router.delete("/rules/{sop_id}/{step_id}")
async def delete_rule(
    sop_id: str,
    step_id: str,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Delete an alert rule."""
    if _alert_manager is None:
        raise HTTPException(status_code=503, detail="Alert manager not initialized")
    _alert_manager.remove_rule(sop_id, step_id)
    record_audit(
        db,
        actor=current_user.username,
        action="alert_rule.delete",
        target=f"{sop_id}/{step_id}",
        request=request,
    )
    db.commit()
    return {"status": "deleted"}


@router.post("/acknowledge-all")
async def acknowledge_all():
    """Acknowledge all unacknowledged alerts."""
    if _alert_manager is None:
        raise HTTPException(status_code=503, detail="Alert manager not initialized")
    count = _alert_manager.acknowledge_all()
    return {"status": "ok", "acknowledged": count}
