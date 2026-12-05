"""User ORM model for authentication."""

from sqlalchemy import Boolean, Column, Integer, String, DateTime
from datetime import datetime, timezone

from backend.models.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, default="operator")  # admin, operator, viewer
    is_active = Column(Boolean, default=True, nullable=False)
    must_change_password = Column(Boolean, default=False, nullable=False)
    token_version = Column(Integer, default=0, nullable=False)
    legacy_default_password_detected = Column(
        Boolean,
        default=False,
        nullable=False,
    )
    admin_recovery_required = Column(
        Boolean,
        default=False,
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
