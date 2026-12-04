"""SQLite persistence for bridge deduplication and pending acknowledgements."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from bridge.core import PendingWrite, TagTarget


class BridgeStateStore:
    """Persist pending writes and completed event IDs across restarts."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(
            self.path,
            check_same_thread=False,
        )
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_writes (
                event_id TEXT PRIMARY KEY,
                target_json TEXT NOT NULL,
                value INTEGER NOT NULL,
                sink TEXT NOT NULL,
                deadline REAL NOT NULL,
                attempts INTEGER NOT NULL,
                resolved TEXT,
                next_notify_at REAL NOT NULL
            )
            """
        )
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS completed_events (
                event_id TEXT PRIMARY KEY,
                completed_at REAL NOT NULL
            )
            """
        )
        self._db.commit()

    def load_pending(self) -> list[PendingWrite]:
        with self._lock:
            rows = self._db.execute(
                """
                SELECT event_id, target_json, value, sink, deadline,
                       attempts, resolved, next_notify_at
                FROM pending_writes
                ORDER BY deadline ASC
                """
            ).fetchall()
        pending = []
        for row in rows:
            target = json.loads(row[1])
            pending.append(PendingWrite(
                event_id=row[0],
                target=TagTarget(**target),
                value=int(row[2]),
                sink=row[3],
                deadline=float(row[4]),
                attempts=int(row[5]),
                resolved=row[6],
                next_notify_at=float(row[7]),
            ))
        return pending

    def save_pending(self, pending: PendingWrite) -> None:
        target = {
            "kind": pending.target.kind,
            "write": pending.target.write,
            "ack": pending.target.ack,
            "ack_mode": pending.target.ack_mode,
        }
        with self._lock:
            self._db.execute(
                """
                INSERT INTO pending_writes (
                    event_id, target_json, value, sink, deadline,
                    attempts, resolved, next_notify_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    target_json=excluded.target_json,
                    value=excluded.value,
                    sink=excluded.sink,
                    deadline=excluded.deadline,
                    attempts=excluded.attempts,
                    resolved=excluded.resolved,
                    next_notify_at=excluded.next_notify_at
                """,
                (
                    pending.event_id,
                    json.dumps(target, separators=(",", ":")),
                    pending.value,
                    pending.sink,
                    pending.deadline,
                    pending.attempts,
                    pending.resolved,
                    pending.next_notify_at,
                ),
            )
            self._db.commit()

    def delete_pending(self, event_id: str) -> None:
        with self._lock:
            self._db.execute(
                "DELETE FROM pending_writes WHERE event_id = ?",
                (event_id,),
            )
            self._db.commit()

    def mark_completed(self, event_id: str, completed_at: float) -> None:
        with self._lock:
            self._db.execute(
                """
                INSERT OR REPLACE INTO completed_events (
                    event_id, completed_at
                ) VALUES (?, ?)
                """,
                (event_id, completed_at),
            )
            self._db.commit()

    def load_completed(self, limit: int = 10000) -> set[str]:
        with self._lock:
            rows = self._db.execute(
                """
                SELECT event_id FROM completed_events
                ORDER BY completed_at DESC LIMIT ?
                """,
                (max(int(limit), 0),),
            ).fetchall()
        return {row[0] for row in rows}

    def is_completed(self, event_id: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM completed_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
        return row is not None

    def close(self) -> None:
        with self._lock:
            self._db.close()
