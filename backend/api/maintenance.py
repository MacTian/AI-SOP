"""Administrative maintenance endpoints: retention and storage status."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.api.auth import enforce_access
from backend.audit import record_audit
from backend.config import settings
from backend.maintenance import disk_usage_report, run_retention
from backend.models.database import SessionLocal, get_db
from backend.models.user import User

router = APIRouter(
    prefix="/api/maintenance",
    tags=["Maintenance"],
    dependencies=[Depends(enforce_access)],
)


@router.get("/status")
async def maintenance_status():
    """Return retention configuration and disk usage summary."""
    return {
        "retention": {
            "enabled": bool(settings.retention_enabled),
            "record_retention_days": int(settings.record_retention_days),
            "screenshot_retention_days": int(
                settings.screenshot_retention_days
            ),
            "max_delete_per_run": int(
                settings.retention_max_delete_per_run
            ),
        },
        "storage": disk_usage_report(),
    }


@router.post("/cleanup")
async def run_cleanup(
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Run retention cleanup immediately and audit the result."""
    result = run_retention(SessionLocal)
    record_audit(
        db,
        actor=current_user.username,
        action="maintenance.cleanup",
        target="retention",
        detail=result,
        request=request,
    )
    db.commit()
    return result
