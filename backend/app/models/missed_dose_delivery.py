"""Durable Telegram delivery for one missed medication occurrence."""

from datetime import datetime
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from app.database import Base


class MissedDoseDelivery(Base):
    __tablename__ = "missed_dose_deliveries"

    id = Column(Integer, primary_key=True)
    occurrence_id = Column(Integer, ForeignKey("medication_occurrences.id"), nullable=False)
    patient_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    alert_id = Column(Integer, ForeignKey("interaction_logs.id"), nullable=False, unique=True)
    legacy_reminder_log_id = Column(Integer, ForeignKey("interaction_logs.id"))
    channel = Column(String(20), nullable=False, default="telegram")
    status = Column(String(32), nullable=False, default="PENDING")
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    next_attempt_at = Column(DateTime)
    lease_until = Column(DateTime)
    claim_token = Column(String(36))
    failure_code = Column(String(64))
    provider_metadata = Column(String(255))
    accepted_at = Column(DateTime)
    acknowledged_at = Column(DateTime)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("occurrence_id", "channel", name="uq_missed_dose_occurrence_channel"),
        UniqueConstraint("legacy_reminder_log_id", name="uq_missed_dose_legacy_reminder"),
        CheckConstraint("status IN ('PENDING','SENDING','PROVIDER_ACCEPTED','FAILED','UNKNOWN','CAREGIVER_ACKNOWLEDGED','SUPERSEDED')", name="ck_missed_dose_status"),
        CheckConstraint("attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts", name="ck_missed_dose_attempt_bounds"),
        Index("ix_missed_dose_retry", "status", "next_attempt_at"),
        Index("ix_missed_dose_lease", "status", "lease_until"),
    )


class MissedDoseDeliveryAttempt(Base):
    __tablename__ = "missed_dose_delivery_attempts"

    id = Column(Integer, primary_key=True)
    delivery_id = Column(Integer, ForeignKey("missed_dose_deliveries.id"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    finished_at = Column(DateTime)
    outcome = Column(String(32), nullable=False, default="SENDING")
    failure_code = Column(String(64))

    __table_args__ = (
        UniqueConstraint("delivery_id", "attempt_number", name="uq_missed_dose_attempt"),
        CheckConstraint("outcome IN ('SENDING','PROVIDER_ACCEPTED','FAILED','UNKNOWN','SUPERSEDED')", name="ck_missed_dose_attempt_outcome"),
    )
