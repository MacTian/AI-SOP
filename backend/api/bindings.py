"""Camera-to-SOP binding API."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.api.auth import enforce_access
from backend.audit import record_audit
from backend.models.database import get_db
from backend.models.user import User
from backend.sop.bindings import SopBinding

router = APIRouter(
    prefix="/api/bindings",
    tags=["Bindings"],
    dependencies=[Depends(enforce_access)],
)

_manager = None
_on_change = None


def set_manager(manager) -> None:
    global _manager
    _manager = manager


def set_on_change_callback(callback) -> None:
    global _on_change
    _on_change = callback


@router.get("/")
async def list_bindings():
    if _manager is None:
        return {"bindings": []}
    return {
        "bindings": [
            binding.model_dump()
            for binding in _manager.list_bindings()
        ]
    }


@router.post("/")
async def create_binding(
    binding: SopBinding,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    if _manager is None:
        raise HTTPException(status_code=503, detail="Bindings not initialized")
    record_audit(
        db,
        actor=current_user.username,
        action="binding.create",
        target=binding.camera_id,
        after=binding.model_dump(),
        request=request,
    )
    _manager.upsert(binding)
    db.commit()
    if _on_change:
        _on_change()
    return {"status": "ok", "binding": binding.model_dump()}


@router.delete("/{camera_id}/{sop_id}")
async def delete_binding(
    camera_id: str,
    sop_id: str,
    request: Request,
    current_user: User = Depends(enforce_access),
    db: Session = Depends(get_db),
):
    if _manager is None:
        raise HTTPException(status_code=503, detail="Bindings not initialized")
    record_audit(
        db,
        actor=current_user.username,
        action="binding.delete",
        target=camera_id,
        detail={"sop_id": sop_id},
        request=request,
    )
    if not _manager.delete(camera_id, sop_id):
        raise HTTPException(status_code=404, detail="Binding not found")
    db.commit()
    if _on_change:
        _on_change()
    return {"status": "deleted", "camera_id": camera_id, "sop_id": sop_id}
