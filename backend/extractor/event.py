"""Event data classes for SOP operation detection."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


@dataclass
class SopEvent:
    """Represents a detected SOP operation event."""
    sop_id: str
    step_id: str
    step_name: str
    status: str  # detected, completed, skipped, error, timeout
    confidence: float = 0.0
    details: dict = field(default_factory=dict)
    camera_id: str = "default"
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    event_id: str = field(default_factory=lambda: uuid4().hex)

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "sop_id": self.sop_id,
            "step_id": self.step_id,
            "step_name": self.step_name,
            "status": self.status,
            "confidence": self.confidence,
            "details": self.details,
            "camera_id": self.camera_id,
            "timestamp": self.timestamp.isoformat(),
        }
