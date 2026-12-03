"""Append-only audit event ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, JSON, String

from backend.models.database import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String, index=True, nullable=False)
    action = Column(String, index=True, nullable=False)
    target = Column(String, index=True, default="")
    payload = Column(JSON, default=dict)
    ip = Column(String, default="")
    user_agent = Column(String, default="")
    occurred_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    prev_hash = Column(
        String, nullable=False, default="", index=True, unique=True
    )
    hash = Column(String, index=True, nullable=False)
