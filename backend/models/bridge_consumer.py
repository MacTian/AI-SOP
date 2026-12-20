"""Last-seen state for optional industrial Bridge consumers."""

from sqlalchemy import Column, Float, JSON, String

from backend.models.database import Base


class BridgeConsumer(Base):
    __tablename__ = "bridge_consumers"

    consumer_id = Column(String, primary_key=True)
    last_seen_epoch = Column(Float, nullable=False)
    info = Column(JSON, nullable=False, default=dict)
