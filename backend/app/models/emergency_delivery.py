from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from app.database import Base


class EmergencyDelivery(Base):
    __tablename__ = "emergency_deliveries"

    id = Column(Integer, primary_key=True)
    symptom_id = Column(Integer, ForeignKey("symptom_logs.id"), nullable=False, index=True)
    channel = Column(String(20), nullable=False)
    status = Column(String(32), nullable=False, default="PENDING")
    payload = Column(Text, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    next_attempt_at = Column(DateTime, nullable=True)
    lease_until = Column(DateTime, nullable=True)
    accepted_at = Column(DateTime, nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    failure_code = Column(String(64), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("symptom_id", "channel", name="uq_emergency_symptom_channel"),)


class EmergencyDeliveryAttempt(Base):
    __tablename__ = "emergency_delivery_attempts"

    id = Column(Integer, primary_key=True)
    delivery_id = Column(Integer, ForeignKey("emergency_deliveries.id"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    outcome = Column(String(32), nullable=False, default="SENDING")
    failure_code = Column(String(64), nullable=True)

    __table_args__ = (UniqueConstraint("delivery_id", "attempt_number", name="uq_emergency_attempt"),)
