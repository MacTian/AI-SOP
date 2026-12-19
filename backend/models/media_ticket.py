"""Short-lived single-use media authentication tickets."""

from sqlalchemy import Column, Float, Integer, String

from backend.models.database import Base


class MediaTicket(Base):
    __tablename__ = "media_tickets"

    token_hash = Column(String, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    token_version = Column(Integer, nullable=False, default=0)
    scope = Column(String, nullable=False, index=True)
    resource = Column(String, nullable=False, index=True)
    expires_at_epoch = Column(Float, nullable=False, index=True)
    used_at_epoch = Column(Float, nullable=True)
