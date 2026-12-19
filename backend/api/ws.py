"""WebSocket endpoint for real-time event push."""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.config import settings
from backend.media_auth import consume_media_ticket

logger = logging.getLogger(__name__)
router = APIRouter()


@dataclass
class _ClientConnection:
    websocket: WebSocket
    queue: asyncio.Queue
    task: asyncio.Task
    user_id: int | None = None
    token_version: int | None = None


class ConnectionManager:
    """Manage bounded per-client queues and independent writer tasks."""

    def __init__(
        self,
        queue_size: int | None = None,
        send_timeout: float | None = None,
    ):
        self._queue_size = max(
            int(
                queue_size
                if queue_size is not None
                else settings.websocket_queue_size
            ),
            1,
        )
        self._send_timeout = max(
            float(
                send_timeout
                if send_timeout is not None
                else settings.websocket_send_timeout_seconds
            ),
            0.01,
        )
        self._connections: dict[WebSocket, _ClientConnection] = {}

    async def connect(
        self,
        ws: WebSocket,
        *,
        user_id: int | None = None,
        token_version: int | None = None,
    ):
        if ws in self._connections:
            return
        queue: asyncio.Queue = asyncio.Queue(maxsize=self._queue_size)
        task = asyncio.create_task(self._writer(ws, queue))
        self._connections[ws] = _ClientConnection(
            ws,
            queue,
            task,
            user_id=user_id,
            token_version=token_version,
        )
        logger.info(
            "WebSocket connected. Total: %s",
            len(self._connections),
        )

    def disconnect(self, ws: WebSocket):
        connection = self._connections.pop(ws, None)
        if connection and not connection.task.done():
            connection.task.cancel()
        logger.info(
            "WebSocket disconnected. Total: %s",
            len(self._connections),
        )

    async def close_user(
        self,
        user_id: int,
        *,
        code: int = 4001,
        reason: str = "Session revoked",
    ) -> int:
        """Close every active WebSocket belonging to one user."""
        targets = [
            (ws, connection)
            for ws, connection in list(self._connections.items())
            if connection.user_id == user_id
        ]
        for ws, connection in targets:
            self._connections.pop(ws, None)
            if not connection.task.done():
                connection.task.cancel()
            try:
                await ws.close(code=code, reason=reason)
            except Exception:
                pass
        return len(targets)

    async def _writer(self, ws: WebSocket, queue: asyncio.Queue):
        try:
            while True:
                data = await queue.get()
                try:
                    await asyncio.wait_for(
                        ws.send_text(data),
                        timeout=self._send_timeout,
                    )
                finally:
                    queue.task_done()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Closing slow/broken WebSocket: %s", exc)
        finally:
            self._connections.pop(ws, None)
            try:
                await ws.close(code=1013, reason="Client too slow")
            except Exception:
                pass

    async def broadcast(self, message: dict):
        """Enqueue to every bounded client queue without awaiting sends."""
        data = json.dumps(message, default=str)
        slow: list[WebSocket] = []
        for ws, connection in list(self._connections.items()):
            try:
                connection.queue.put_nowait(data)
            except asyncio.QueueFull:
                slow.append(ws)

        for ws in slow:
            self.disconnect(ws)
            try:
                await ws.close(code=1013, reason="Client queue full")
            except Exception:
                pass

    @property
    def count(self) -> int:
        return len(self._connections)


manager = ConnectionManager()
# How often a quiet socket is re-checked against the user row.
_SESSION_REVALIDATE_SECONDS = 2.0
_broadcast_loop: asyncio.AbstractEventLoop | None = None
_broadcast_queue: asyncio.Queue | None = None
_broadcast_worker: asyncio.Task | None = None
_broadcast_dropped = 0


def start_broadcast_worker(maxsize: int | None = None) -> None:
    """Start the single bounded event-to-WebSocket fan-out worker."""
    global _broadcast_loop, _broadcast_queue, _broadcast_worker
    global _broadcast_dropped
    if _broadcast_worker is not None and not _broadcast_worker.done():
        return
    _broadcast_loop = asyncio.get_running_loop()
    _broadcast_queue = asyncio.Queue(
        maxsize=max(
            int(
                maxsize
                if maxsize is not None
                else settings.websocket_broadcast_queue_size
            ),
            1,
        )
    )
    _broadcast_dropped = 0
    _broadcast_worker = asyncio.create_task(_broadcast_worker_loop())


async def stop_broadcast_worker() -> None:
    global _broadcast_loop, _broadcast_queue, _broadcast_worker
    if _broadcast_worker is not None:
        _broadcast_worker.cancel()
        await asyncio.gather(_broadcast_worker, return_exceptions=True)
    _broadcast_worker = None
    _broadcast_queue = None
    _broadcast_loop = None


def _enqueue_broadcast(event_type: str, payload: dict) -> bool:
    global _broadcast_dropped
    if _broadcast_queue is None:
        return False
    item = (event_type, payload)
    try:
        _broadcast_queue.put_nowait(item)
    except asyncio.QueueFull:
        try:
            _broadcast_queue.get_nowait()
            _broadcast_queue.task_done()
        except asyncio.QueueEmpty:
            pass
        _broadcast_dropped += 1
        try:
            _broadcast_queue.put_nowait(item)
        except asyncio.QueueFull:
            _broadcast_dropped += 1
            return False
    return True


def queue_broadcast(event_type: str, payload: dict) -> bool:
    """Queue one broadcast from any thread without creating a task per event."""
    loop = _broadcast_loop
    if loop is None or loop.is_closed() or _broadcast_queue is None:
        return False
    try:
        loop.call_soon_threadsafe(_enqueue_broadcast, event_type, payload)
        return True
    except RuntimeError:
        return False


def broadcast_queue_status() -> dict:
    return {
        "queue_depth": (
            _broadcast_queue.qsize()
            if _broadcast_queue is not None
            else 0
        ),
        "queue_capacity": (
            _broadcast_queue.maxsize
            if _broadcast_queue is not None
            else 0
        ),
        "dropped": _broadcast_dropped,
        "running": bool(
            _broadcast_worker is not None
            and not _broadcast_worker.done()
        ),
    }


async def _broadcast_worker_loop() -> None:
    while True:
        event_type, payload = await _broadcast_queue.get()
        try:
            await manager.broadcast({
                "type": event_type,
                "payload": payload,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("WebSocket broadcast failed")
        finally:
            _broadcast_queue.task_done()


def _ws_session_valid(user_id: int, token_version: int) -> bool:
    from backend.api.auth import is_session_valid
    from backend.models.database import SessionLocal

    db = SessionLocal()
    try:
        return is_session_valid(db, user_id, token_version)
    finally:
        db.close()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """Main WebSocket endpoint. Clients receive real-time SOP events."""
    # Accept first so auth failures arrive as application close code 4001.
    # Closing before accept produces an HTTP 403 and browsers cannot distinguish
    # it from a transport failure.
    await ws.accept()

    try:
        from backend.models.database import SessionLocal
        from backend.models.user import User
        from backend.api.auth import _get_user_from_token

        db = SessionLocal()
        try:
            user = None
            authorization = ws.headers.get("authorization", "")
            if authorization.lower().startswith("bearer "):
                user = _get_user_from_token(
                    authorization.split(None, 1)[1],
                    db,
                )
            else:
                ticket = ws.query_params.get("ticket")
                if ticket:
                    user = consume_media_ticket(
                        db,
                        ticket,
                        scope="websocket",
                        resource="ws",
                    )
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

    session_user_id = int(user.id)
    session_token_version = int(getattr(user, "token_version", 0) or 0)
    await manager.connect(
        ws,
        user_id=session_user_id,
        token_version=session_token_version,
    )
    try:
        while True:
            try:
                data = await asyncio.wait_for(
                    ws.receive_text(),
                    timeout=_SESSION_REVALIDATE_SECONDS,
                )
            except asyncio.TimeoutError:
                if not _ws_session_valid(
                    session_user_id,
                    session_token_version,
                ):
                    await ws.close(code=4001, reason="Session revoked")
                    break
                continue
            # Re-check on every inbound message; a non-ping client must not
            # be able to keep a revoked session alive forever.
            if not _ws_session_valid(
                session_user_id,
                session_token_version,
            ):
                await ws.close(code=4001, reason="Session revoked")
                break
            if data == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(ws)


async def broadcast_event(event_type: str, payload: dict):
    """Broadcast an event to all WebSocket clients."""
    queue_broadcast(event_type, payload)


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
