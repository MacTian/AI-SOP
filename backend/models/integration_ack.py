"""Integration acknowledgement ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, JSON, String, UniqueConstraint

from backend.models.database import Base


class IntegrationAck(Base):
    """Acknowledgement state for an externally delivered SOP event."""

    __tablename__ = "integration_acks"
    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "sink",
            name="uq_integration_ack_event_sink",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, index=True, nullable=False)
    sink = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    detail = Column(JSON, default=dict)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    acked_at = Column(DateTime(timezone=True), nullable=True)
