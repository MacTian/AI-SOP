"""Camera-to-SOP binding API."""

from fastapi import APIRouter, Depends, HTTPException

from backend.api.auth import get_current_user
from backend.sop.bindings import SopBinding

router = APIRouter(
    prefix="/api/bindings",
    tags=["Bindings"],
    dependencies=[Depends(get_current_user)],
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
async def create_binding(binding: SopBinding):
    if _manager is None:
        raise HTTPException(status_code=503, detail="Bindings not initialized")
    _manager.upsert(binding)
    if _on_change:
        _on_change()
    return {"status": "ok", "binding": binding.model_dump()}


@router.delete("/{camera_id}/{sop_id}")
async def delete_binding(camera_id: str, sop_id: str):
    if _manager is None:
        raise HTTPException(status_code=503, detail="Bindings not initialized")
    if not _manager.delete(camera_id, sop_id):
        raise HTTPException(status_code=404, detail="Binding not found")
    if _on_change:
        _on_change()
    return {"status": "deleted", "camera_id": camera_id, "sop_id": sop_id}
