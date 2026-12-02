"""Dead-letter inspection and replay API."""

from fastapi import APIRouter, Depends, HTTPException

from backend.api.auth import get_current_user

router = APIRouter(
    prefix="/api/integrations",
    tags=["Integrations"],
    dependencies=[Depends(get_current_user)],
)

_dispatcher = None
_store = None


def set_dependencies(dispatcher, store) -> None:
    global _dispatcher, _store
    _dispatcher = dispatcher
    _store = store


@router.get("/dead-letters")
async def list_dead_letters(limit: int = 100):
    if _store is None:
        return {"dead_letters": []}
    return {
        "dead_letters": [
            record.model_dump(mode="json")
            for record in _store.list_records(limit=limit)
        ]
    }


@router.post("/dead-letters/{record_id}/replay")
async def replay_dead_letter(record_id: str):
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
    return {"status": "queued", "id": record.id, "sink": record.sink_name}


@router.delete("/dead-letters/{record_id}")
async def delete_dead_letter(record_id: str):
    if _store is None:
        raise HTTPException(status_code=503, detail="Integrations not initialized")
    if not _store.delete(record_id):
        raise HTTPException(status_code=404, detail="Dead letter not found")
    return {"status": "deleted", "id": record_id}
