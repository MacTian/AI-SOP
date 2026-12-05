"""Durable outbox for external integration events."""

from sqlalchemy import (
    Column,
    Float,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)

from backend.models.database import Base


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "event_type",
            name="uq_outbox_event_type",
        ),
    )

    id = Column(Integer, primary_key=True)
    event_id = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False, index=True)
    payload = Column(JSON, nullable=False, default=dict)
    status = Column(String, nullable=False, default="pending", index=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    next_attempt_epoch = Column(Float, nullable=False, index=True)
    last_error = Column(String, nullable=True)
    created_at_epoch = Column(Float, nullable=False, index=True)
    delivered_at_epoch = Column(Float, nullable=True)
