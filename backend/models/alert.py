"""Persistent alert rules and alert history ORM models."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)

from backend.models.database import Base


class AlertRuleRecord(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        UniqueConstraint(
            "sop_id",
            "step_id",
            name="uq_alert_rule_step",
        ),
    )

    id = Column(Integer, primary_key=True)
    sop_id = Column(String, nullable=False, index=True)
    step_id = Column(String, nullable=False, index=True)
    level = Column(String, nullable=False, default="warning")
    escalation_count = Column(Integer, nullable=False, default=3)
    cooldown = Column(Integer, nullable=False, default=0)


class AlertRecord(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True)
    alert_id = Column(String, nullable=False, unique=True, index=True)
    level = Column(String, nullable=False, index=True)
    sop_id = Column(String, nullable=False, index=True)
    step_id = Column(String, nullable=False)
    step_name = Column(String, nullable=False, default="")
    message = Column(String, nullable=False)
    camera_id = Column(String, nullable=False, default="default")
    details = Column(JSON, nullable=False, default=dict)
    timestamp = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    acknowledged = Column(Boolean, nullable=False, default=False)
    repeat_count = Column(Integer, nullable=False, default=1)


class AlertState(Base):
    """Persisted cooldown/escalation counters for one camera-step key."""

    __tablename__ = "alert_states"

    state_key = Column(String, primary_key=True)
    last_alert_time_epoch = Column(Float, nullable=False, default=0.0)
    repeat_count = Column(Integer, nullable=False, default=0)
