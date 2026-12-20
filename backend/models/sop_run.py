"""Terminal SOP instance outcomes used for instance-level completion rates."""

from sqlalchemy import Column, DateTime, Integer, JSON, String

from backend.models.database import Base


class SopRun(Base):
    __tablename__ = "sop_runs"

    id = Column(Integer, primary_key=True)
    run_id = Column(String, nullable=False, unique=True, index=True)
    sop_id = Column(String, nullable=False, index=True)
    camera_id = Column(String, nullable=False, default="default", index=True)
    outcome = Column(String, nullable=False, index=True)  # completed | failed
    definition_version = Column(String, nullable=False, default="")
    definition_hash = Column(String, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    total_steps = Column(Integer, nullable=False, default=0)
    completed_step_count = Column(Integer, nullable=False, default=0)
    skipped_step_count = Column(Integer, nullable=False, default=0)
    failed_step_ids = Column(JSON, nullable=False, default=list)
