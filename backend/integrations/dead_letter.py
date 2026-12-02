"""Durable JSONL storage for failed integration events."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field


class DeadLetterRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    sink_name: str
    event_type: str
    payload: dict
    error: str
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class DeadLetterStore:
    """Append-only dead-letter store with deterministic rewrite operations."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def append(
        self,
        sink_name: str,
        event_type: str,
        payload: dict,
        error: str,
    ) -> DeadLetterRecord:
        record = DeadLetterRecord(
            sink_name=sink_name,
            event_type=event_type,
            payload=payload,
            error=error,
        )
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        record.model_dump(mode="json"),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        return record

    def list_records(self, limit: int = 100) -> list[DeadLetterRecord]:
        with self._lock:
            records = self._read_all()
        return records[-max(limit, 0):]

    def get(self, record_id: str) -> DeadLetterRecord | None:
        with self._lock:
            return next(
                (
                    record
                    for record in self._read_all()
                    if record.id == record_id
                ),
                None,
            )

    def delete(self, record_id: str) -> bool:
        with self._lock:
            records = self._read_all()
            remaining = [
                record for record in records
                if record.id != record_id
            ]
            if len(remaining) == len(records):
                return False
            self._write_all(remaining)
            return True

    def stats(self) -> dict:
        with self._lock:
            return {
                "path": str(self.path),
                "count": len(self._read_all()),
            }

    def _read_all(self) -> list[DeadLetterRecord]:
        if not self.path.exists():
            return []
        records = []
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    records.append(
                        DeadLetterRecord.model_validate_json(line)
                    )
        return records

    def _write_all(self, records: list[DeadLetterRecord]) -> None:
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(
                    json.dumps(
                        record.model_dump(mode="json"),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        temp_path.replace(self.path)
