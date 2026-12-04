"""WebSocket endpoint for real-time event push."""

import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


class ConnectionManager:
    """Manages active WebSocket connections."""

    def __init__(self):
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        self._connections.append(ws)
        logger.info(f"WebSocket connected. Total: {len(self._connections)}")

    def disconnect(self, ws: WebSocket):
        self._connections.remove(ws)
        logger.info(f"WebSocket disconnected. Total: {len(self._connections)}")

    async def broadcast(self, message: dict):
        """Send a message to all connected clients."""
        data = json.dumps(message, default=str)
        dead = []
        for ws in self._connections:
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.remove(ws)

    @property
    def count(self) -> int:
        return len(self._connections)


# Global connection manager instance
manager = ConnectionManager()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """Main WebSocket endpoint. Clients receive real-time SOP events."""
    # Accept first so auth failures arrive as application close code 4001.
    # Closing before accept produces an HTTP 403 and browsers cannot distinguish
    # it from a transport failure.
    await ws.accept()

    # Authenticate via query param token
    token = ws.query_params.get("token")
    if not token:
        await ws.close(code=4001, reason="Missing token")
        return

    try:
        # Must use the same JWT library as auth.py (python-jose); PyJWT is not a
        # dependency of this project, so `import jwt` would always fail here.
        from jose import jwt

        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        username = payload.get("sub")
        if not username:
            await ws.close(code=4001, reason="Invalid token")
            return

        # Re-check the database so deleted/disabled users lose WebSocket access.
        from backend.models.database import SessionLocal
        from backend.models.user import User

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.username == username).first()
            if (
                user is None
                or not getattr(user, "is_active", True)
                or getattr(user, "must_change_password", False)
            ):
                await ws.close(code=4001, reason="Invalid token")
                return
        finally:
            db.close()
    except Exception:
        await ws.close(code=4001, reason="Invalid token")
        return

    await manager.connect(ws)
    try:
        while True:
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(ws)


async def broadcast_event(event_type: str, payload: dict):
    """Broadcast an event to all WebSocket clients."""
    await manager.broadcast({
        "type": event_type,
        "payload": payload,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


async def heartbeat_loop(interval: int = 5):
    """Background heartbeat to keep connections alive."""
    while True:
        await asyncio.sleep(interval)
        if manager.count > 0:
            await manager.broadcast({
                "type": "heartbeat",
                "connections": manager.count,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
