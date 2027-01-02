"""SOP REST API endpoints."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.config import settings
from backend.models.database import get_db
from backend.models.user import User
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.sop_manager import SopManager, validate_sop_id
from backend.api.auth import enforce_access

router = APIRouter(
    prefix="/api/sop", tags=["SOP"],
    dependencies=[Depends(enforce_access)],
)
manager = SopManager()

# Template manager points to templates subdirectory
_template_dir = Path(settings.sop_dir) / "templates"
_template_manager = SopManager(sop_dir=str(_template_dir))

# Callback invoked after SOP create/delete, wired by main.py to reload rules
_on_change_callback = None


def set_on_change_callback(callback):
    global _on_change_callback
    _on_change_callback = callback


class SopCreateRequest(BaseModel):
    """Request body for creating/updating an SOP."""
    sop_id: str
    name: str
    version: str = "1.0"
    description: str = ""
    max_total_duration: int = Field(default=3600, ge=0, le=86400)
    steps: list[SopStep]


@router.get("/list")
async def list_sops():
    """List all available SOP definitions."""
    return {"sops": manager.list_sops()}


@router.get("/{sop_id}")
async def get_sop(sop_id: str):
    """Get a specific SOP definition by ID."""
    try:
        sop = manager.load(sop_id)
        return sop.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"SOP '{sop_id}' not found")


@router.get("/{sop_id}/history")
async def list_sop_history(sop_id: str):
    """List archived versions for an SOP."""
    try:
        validate_sop_id(sop_id)
        return {"history": manager.list_history(sop_id)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{sop_id}/history/{history_id}")
async def get_sop_history(sop_id: str, history_id: str):
    """Get one archived SOP version."""
    try:
        definition = manager.load_history(sop_id, history_id)
        return definition.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="History version not found")


@router.post("/{sop_id}/history/{history_id}/restore")
async def restore_sop_history(
    sop_id: str,
    history_id: str,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Restore an archived SOP version and archive the current one."""
    validate_sop_id(sop_id)
    try:
        restored = manager.load_history(sop_id, history_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="History version not found")
    try:
        before = manager.load(sop_id).model_dump()
    except (FileNotFoundError, ValueError):
        before = None
    manager.restore(sop_id, history_id)
    record_audit(
        db,
        actor=current_user.username,
        action="sop.restore",
        target=sop_id,
        before=before,
        after=restored.model_dump(),
        detail={"history_id": history_id},
        request=request,
    )
    db.commit()
    if _on_change_callback:
        _on_change_callback()
    return {
        "status": "restored",
        "sop_id": sop_id,
        "version": restored.version,
    }


@router.post("/")
async def create_sop(
    req: SopCreateRequest,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Create or update an SOP definition."""
    validate_sop_id(req.sop_id)
    try:
        before = manager.load(req.sop_id).model_dump()
    except (FileNotFoundError, ValueError):
        before = None
    sop = SopDefinition(
        sop_id=req.sop_id,
        name=req.name,
        version=req.version,
        description=req.description,
        steps=req.steps,
        max_total_duration=req.max_total_duration,
    )
    record_audit(
        db,
        actor=current_user.username,
        action="sop.create",
        target=sop.sop_id,
        before=before,
        after=sop.model_dump(),
        request=request,
    )
    manager.save(sop)
    db.commit()
    if _on_change_callback:
        _on_change_callback()
    return {"status": "ok", "sop_id": sop.sop_id}


@router.delete("/{sop_id}")
async def delete_sop(
    sop_id: str,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Delete an SOP definition."""
    try:
        before = manager.load(sop_id).model_dump()
    except (FileNotFoundError, ValueError):
        before = None

    record_audit(
        db,
        actor=current_user.username,
        action="sop.delete",
        target=sop_id,
        before=before,
        request=request,
    )

    try:
        if not manager.delete(sop_id):
            raise HTTPException(status_code=404, detail=f"SOP '{sop_id}' not found")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.commit()
    if _on_change_callback:
        _on_change_callback()
    return {"status": "deleted", "sop_id": sop_id}


# --- Template endpoints ---

@router.get("/templates/list")
async def list_templates():
    """List available SOP templates."""
    return {"templates": _template_manager.list_sops()}


@router.get("/templates/{template_id}")
async def get_template(template_id: str):
    """Get a specific template definition."""
    validate_sop_id(template_id)
    try:
        sop = _template_manager.load(template_id)
        return sop.model_dump()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")


class UseTemplateRequest(BaseModel):
    sop_id: str
    name: str
    description: str = ""


@router.post("/templates/{template_id}/use")
async def use_template(
    template_id: str,
    req: UseTemplateRequest,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    """Create a new SOP based on a template."""
    validate_sop_id(template_id)
    validate_sop_id(req.sop_id)
    try:
        template = _template_manager.load(template_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")

    # Create new SOP from template
    new_sop = SopDefinition(
        sop_id=req.sop_id,
        name=req.name,
        version="1.0",
        description=req.description or template.description,
        steps=template.steps,
        max_total_duration=template.max_total_duration,
    )
    record_audit(
        db,
        actor=current_user.username,
        action="sop.create_from_template",
        target=new_sop.sop_id,
        after=new_sop.model_dump(),
        detail={"template_id": template_id},
        request=request,
    )
    manager.save(new_sop)
    db.commit()
    if _on_change_callback:
        _on_change_callback()
    return {"status": "ok", "sop_id": new_sop.sop_id, "step_count": len(new_sop.steps)}
