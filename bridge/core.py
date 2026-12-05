"""Transport-agnostic bridge core.

The core maps SOP events to tag writes, tracks pending acknowledgements, and
reports ack/timeout results back to the backend. It deliberately has no OPC UA
or Modbus imports so it can be unit-tested with fake clients.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time

STATUS_CODES = {
    "detected": 0,
    "completed": 1,
    "timeout": 2,
    "error": 3,
    "skipped": 4,
}

_MAX_COMPLETED_IDS = 10000


def required_transports(rules: list["MappingRule"]) -> set[str]:
    """Return the transports referenced by the configured mappings."""
    return {rule.target.kind for rule in rules}


@dataclass(frozen=True)
class TagTarget:
    """A write tag plus the optional ack tag for one transport."""

    kind: str
    write: str | int
    ack: str | int | None = None
    ack_mode: str = "level"  # "level" or "edge"

    def __post_init__(self):
        if self.kind not in {"opcua", "modbus"}:
            raise ValueError(f"Unsupported bridge transport: {self.kind}")
        if self.ack_mode not in {"level", "edge"}:
            raise ValueError(
                f"Unsupported ack mode: {self.ack_mode}"
            )


@dataclass(frozen=True)
class MappingRule:
    """First matching rule wins. ``*`` matches any SOP/step."""

    sop_id: str
    step_id: str
    statuses: tuple[str, ...] | None
    target: TagTarget

    def __post_init__(self):
        if self.statuses is not None and not isinstance(self.statuses, tuple):
            object.__setattr__(self, "statuses", tuple(self.statuses))

    def matches(self, payload: dict) -> bool:
        if self.sop_id != "*" and payload.get("sop_id") != self.sop_id:
            return False
        if self.step_id != "*" and payload.get("step_id") != self.step_id:
            return False
        if self.statuses is not None:
            return payload.get("status") in self.statuses
        return True


@dataclass
class PendingWrite:
    event_id: str
    target: TagTarget
    value: int
    sink: str
    deadline: float
    attempts: int = 1
    resolved: str | None = None
    next_notify_at: float = 0.0


class BridgeProcessor:
    """Map events to tag writes and track acknowledgement state."""

    def __init__(
        self,
        rules: list[MappingRule],
        clients: dict[str, object],
        notifier,
        ack_timeout_seconds: float = 5.0,
        max_write_attempts: int = 3,
        notify_retry_seconds: float = 1.0,
        clock=time.time,
        state_store=None,
    ):
        self.rules = list(rules)
        self.clients = dict(clients)
        self.notifier = notifier
        self.ack_timeout_seconds = max(ack_timeout_seconds, 0.0)
        self.max_write_attempts = max(max_write_attempts, 1)
        self.notify_retry_seconds = max(notify_retry_seconds, 0.0)
        self._clock = clock
        self._state_store = state_store
        self._lock = threading.RLock()
        self._pending: dict[str, PendingWrite] = {}
        self._completed: set[str] = (
            state_store.load_completed(_MAX_COMPLETED_IDS)
            if state_store is not None
            else set()
        )
        if state_store is not None:
            for pending in state_store.load_pending():
                self._pending[pending.event_id] = pending
        self._written = 0
        self._failed = 0
        self._ignored = 0
        self._acks = 0
        self._last_error: str | None = None

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def handle_event(self, payload: dict) -> bool:
        """Write the mapped tag once for a new event. Returns True if written."""
        with self._lock:
            return self._handle_event(payload)

    def _handle_event(self, payload: dict) -> bool:
        event_id = payload.get("event_id")
        if not event_id:
            self._ignored += 1
            return False
        if event_id in self._pending or event_id in self._completed:
            return False

        rule = self._resolve(payload)
        if rule is None:
            self._ignored += 1
            return False

        client = self.clients.get(rule.target.kind)
        if client is None:
            self._ignored += 1
            return False

        value = STATUS_CODES.get(str(payload.get("status", "")).lower(), 0)

        # Edge mode clears a sticky ack before writing the new status so a
        # retained value from the previous event cannot acknowledge this one.
        if (
            rule.target.ack_mode == "edge"
            and rule.target.ack is not None
        ):
            try:
                client.write(rule.target.ack, 0)
            except Exception as exc:
                self._last_error = str(exc)

        written = False
        for _ in range(self.max_write_attempts):
            try:
                client.write(rule.target.write, value)
                written = True
                break
            except Exception as exc:
                self._last_error = str(exc)

        if not written:
            self._failed += 1
            now = self._clock()
            self._pending[event_id] = PendingWrite(
                event_id=event_id,
                target=rule.target,
                value=value,
                sink=rule.target.kind,
                deadline=now,
                resolved="failed",
                next_notify_at=now,
            )
            if self._state_store is not None:
                self._state_store.save_pending(self._pending[event_id])
            return False

        self._pending[event_id] = PendingWrite(
            event_id=event_id,
            target=rule.target,
            value=value,
            sink=rule.target.kind,
            deadline=self._clock() + self.ack_timeout_seconds,
        )
        if self._state_store is not None:
            self._state_store.save_pending(self._pending[event_id])
        self._written += 1
        return True

    def tick(self) -> list[dict]:
        """Poll pending acknowledgements and report ack/timeout results."""
        with self._lock:
            return self._tick()

    def _tick(self) -> list[dict]:
        now = self._clock()
        results: list[dict] = []

        for event_id, pending in list(self._pending.items()):
            if pending.resolved is None:
                if self._poll(pending.target):
                    pending.resolved = "acked"
                elif now >= pending.deadline:
                    pending.resolved = "timeout"
                else:
                    continue
                pending.next_notify_at = now
                if self._state_store is not None:
                    self._state_store.save_pending(pending)

            if now < pending.next_notify_at:
                continue

            if self._finish(pending, pending.resolved, now):
                results.append(
                    {
                        "event_id": event_id,
                        "status": pending.resolved,
                        "sink": pending.sink,
                    }
                )

        return results

    def stats(self) -> dict:
        return {
            "written": self._written,
            "failed": self._failed,
            "ignored": self._ignored,
            "acks": self._acks,
            "pending": len(self._pending),
            "last_error": self._last_error,
        }

    def _resolve(self, payload: dict) -> MappingRule | None:
        for rule in self.rules:
            if rule.matches(payload):
                return rule
        return None

    def _poll(self, target: TagTarget) -> bool:
        if target.ack is None:
            return False
        client = self.clients.get(target.kind)
        if client is None:
            return False
        try:
            return bool(client.read(target.ack))
        except Exception as exc:
            self._last_error = str(exc)
            return False

    def _finish(self, pending: PendingWrite, status: str, now: float) -> bool:
        detail = {
            "value": pending.value,
            "deadline": pending.deadline,
            "observed_at": now,
        }
        try:
            self.notifier.post_ack(
                pending.event_id, pending.sink, status, detail
            )
        except Exception as exc:
            self._last_error = str(exc)
            pending.next_notify_at = (
                self._clock() + self.notify_retry_seconds
            )
            if self._state_store is not None:
                self._state_store.save_pending(pending)
            return False

        self._pending.pop(pending.event_id, None)
        if self._state_store is not None:
            self._state_store.delete_pending(pending.event_id)
        self._remember(pending.event_id)
        self._acks += 1
        return True

    def _remember(self, event_id: str):
        if len(self._completed) >= _MAX_COMPLETED_IDS:
            self._completed.pop()
        self._completed.add(event_id)
        if self._state_store is not None:
            self._state_store.mark_completed(event_id, self._clock())
