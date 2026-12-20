"""WebSocket backpressure and bounded broadcast queue regressions."""

from __future__ import annotations

import asyncio
import time


class _FastWebSocket:
    def __init__(self):
        self.sent = []
        self.closed = None

    async def send_text(self, data):
        self.sent.append(data)

    async def close(self, code=1000, reason=None):
        self.closed = (code, reason)


class _SlowWebSocket(_FastWebSocket):
    async def send_text(self, data):
        await asyncio.sleep(10)
        self.sent.append(data)


def test_slow_client_does_not_block_fast_client():
    from backend.api.ws import ConnectionManager

    async def scenario():
        manager = ConnectionManager(
            queue_size=2,
            send_timeout=0.05,
        )
        slow = _SlowWebSocket()
        fast = _FastWebSocket()
        await manager.connect(slow)
        await manager.connect(fast)

        started = time.monotonic()
        await asyncio.wait_for(
            manager.broadcast({"type": "sop_event", "payload": {"n": 1}}),
            timeout=0.2,
        )
        await asyncio.wait_for(
            manager.broadcast({"type": "sop_event", "payload": {"n": 2}}),
            timeout=0.2,
        )
        elapsed = time.monotonic() - started
        deadline = time.monotonic() + 1.0
        while slow.closed is None and time.monotonic() < deadline:
            await asyncio.sleep(0.01)

        assert elapsed < 0.2
        assert len(fast.sent) == 2
        assert slow.closed is not None
        assert manager.count == 1
        manager.disconnect(fast)
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_broadcast_queue_is_bounded_and_tracks_drops():
    from backend.api import ws

    async def scenario():
        await ws.stop_broadcast_worker()
        ws.start_broadcast_worker(maxsize=2)
        for index in range(10):
            ws._enqueue_broadcast("sop_event", {"n": index})
        snapshot = ws.broadcast_queue_status()

        assert snapshot["queue_depth"] <= 2
        assert snapshot["dropped"] >= 8
        await ws.stop_broadcast_worker()

    asyncio.run(scenario())


def test_disconnect_cancels_writer_and_releases_queue():
    from backend.api.ws import ConnectionManager

    async def scenario():
        manager = ConnectionManager(queue_size=2, send_timeout=1)
        socket = _FastWebSocket()
        await manager.connect(socket)
        connection = manager._connections[socket]
        manager.disconnect(socket)
        await asyncio.sleep(0)

        assert manager.count == 0
        assert connection.task.cancelled() or connection.task.done()

    asyncio.run(scenario())
