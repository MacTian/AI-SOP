"""Atomic file store for in-flight SOP runtime snapshots."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

SNAPSHOT_VERSION = 1


class SopStateStore:
    """Persist non-terminal StateMachineEngine instances across restarts."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def save(self, state_machine) -> bool:
        """Write a snapshot atomically; failures never break the caller."""
        with self._lock:
            payload = {
                "version": SNAPSHOT_VERSION,
                "saved_at": time.time(),
                "instances": state_machine.snapshot(),
            }
            tmp_path = self.path.with_name(
                f".{self.path.name}.{os.getpid()}.tmp"
            )
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(tmp_path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False)
                os.replace(tmp_path, self.path)
                return True
            except OSError as exc:
                logger.warning(
                    "Failed to persist SOP state snapshot to %s: %s",
                    self.path,
                    exc,
                )
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
                return False

    def load(self) -> list[dict]:
        """Read snapshots; corrupt or missing files yield an empty list."""
        if not self.path.exists():
            return []
        try:
            with open(self.path, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.warning(
                "Ignoring unreadable SOP state snapshot %s: %s",
                self.path,
                exc,
            )
            return []
        if not isinstance(payload, dict):
            return []
        if payload.get("version") != SNAPSHOT_VERSION:
            logger.warning(
                "Ignoring unsupported SOP snapshot version: %s",
                payload.get("version"),
            )
            return []
        instances = payload.get("instances")
        if not isinstance(instances, list):
            return []
        return [item for item in instances if isinstance(item, dict)]
