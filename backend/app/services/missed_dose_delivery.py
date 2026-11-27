"""Occurrence keyed missed dose delivery with bounded retries and recoverable leases.

PENDING and due FAILED/UNKNOWN are retryable. An expired SENDING lease is
retryable. PROVIDER_ACCEPTED, CAREGIVER_ACKNOWLEDGED and SUPERSEDED are terminal.
Exhausted FAILED/UNKNOWN remain queryable for operator review. A timeout can
mean Telegram accepted the message, so retrying UNKNOWN may duplicate it.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import logging
import re
from uuid import uuid4

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.core.notifier import TelegramDeliveryUnknown, send_telegram_alert
from app.core.occurrence_lock import begin_occurrence_write
from app.database import SessionLocal
from app.models.interaction_log import InteractionLog
from app.models.missed_dose_delivery import MissedDoseDelivery, MissedDoseDeliveryAttempt
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.schedule import Schedule

logger = logging.getLogger(__name__)
LEASE_SECONDS = 45
MAX_ATTEMPTS = 3


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def eligible(db, occurrence, now):
    if not occurrence or occurrence.status != OccurrenceStatus.TRIGGERED or not occurrence.timezone_verified:
        return False
    if not occurrence.triggered_at or occurrence.triggered_at > now or occurrence.acknowledged_at:
        return False
    schedule = db.get(Schedule, occurrence.schedule_id)
    if not (schedule and schedule.is_active and schedule.elder_id == occurrence.elder_id
            and schedule.verified_by and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", schedule.target_time or "")
            and occurrence.scheduled_at_utc <= now):
        return False
    return db.query(InteractionLog.id).filter(
        InteractionLog.schedule_id == occurrence.schedule_id,
        InteractionLog.elder_id == occurrence.elder_id,
        InteractionLog.event_type == "user_responded",
        InteractionLog.timestamp >= occurrence.triggered_at,
        InteractionLog.timestamp <= now,
    ).first() is None


def ensure_delivery(occurrence_id, *, session_factory=SessionLocal, now=None):
    """Create one logical alert, serialized with medication ACKs."""
    now = now or utcnow()
    db = session_factory()
    try:
        begin_occurrence_write(db)
        occ = db.query(MedicationOccurrence).filter_by(id=occurrence_id).with_for_update().first()
        if not eligible(db, occ, now):
            db.rollback()
            return None
        existing = db.query(MissedDoseDelivery).filter_by(occurrence_id=occ.id, channel="telegram").first()
        if existing:
            result = existing.id
            db.commit()
            return result
        alert = InteractionLog(schedule_id=occ.schedule_id, elder_id=occ.elder_id,
                               event_type="alert", device_action="UNRESPONSIVE_ALERT",
                               response_content=str(occ.id), timestamp=now)
        db.add(alert)
        db.flush()
        row = MissedDoseDelivery(occurrence_id=occ.id, patient_id=occ.elder_id,
                                 alert_id=alert.id, channel="telegram", status="PENDING",
                                 attempts=0, max_attempts=MAX_ATTEMPTS,
                                 next_attempt_at=now, created_at=now, updated_at=now)
        db.add(row)
        db.commit()
        return row.id
    except IntegrityError:
        db.rollback()
        row = db.query(MissedDoseDelivery.id).filter_by(occurrence_id=occurrence_id, channel="telegram").first()
        return row.id if row else None
    finally:
        db.close()


def claim(delivery_id, *, session_factory=SessionLocal, now=None):
    now = now or utcnow()
    db = session_factory()
    try:
        begin_occurrence_write(db)
        row = db.query(MissedDoseDelivery).filter_by(id=delivery_id).first()
        if not row:
            db.rollback()
            return None
        occ = db.query(MedicationOccurrence).filter_by(id=row.occurrence_id).with_for_update().first()
        if not eligible(db, occ, now):
            if row.status not in ("PROVIDER_ACCEPTED", "CAREGIVER_ACKNOWLEDGED", "SUPERSEDED"):
                row.status, row.next_attempt_at, row.lease_until = "SUPERSEDED", None, None
                row.failure_code = "OCCURRENCE_INELIGIBLE"
            db.commit()
            return None
        if row.attempts >= row.max_attempts or not (
            row.status in ("PENDING", "FAILED", "UNKNOWN") and row.next_attempt_at is not None
            and row.next_attempt_at <= now or row.status == "SENDING"
            and row.lease_until is not None and row.lease_until <= now
        ):
            db.rollback()
            return None
        if row.status == "SENDING":
            previous = db.query(MissedDoseDeliveryAttempt).filter_by(
                delivery_id=row.id, attempt_number=row.attempts).first()
            if previous and previous.outcome == "SENDING":
                previous.outcome, previous.failure_code, previous.finished_at = "UNKNOWN", "LEASE_EXPIRED", now
        token = str(uuid4())
        # Compare and swap protects even if a caller bypasses row locking.
        old_attempts = row.attempts
        old_status = row.status
        db.expire(row)
        changed = db.query(MissedDoseDelivery).filter(
            MissedDoseDelivery.id == delivery_id,
            MissedDoseDelivery.attempts == old_attempts,
            MissedDoseDelivery.attempts < MissedDoseDelivery.max_attempts,
            MissedDoseDelivery.status == old_status,
            or_((MissedDoseDelivery.status.in_(("PENDING", "FAILED", "UNKNOWN"))
                 & (MissedDoseDelivery.next_attempt_at <= now)),
                ((MissedDoseDelivery.status == "SENDING") & (MissedDoseDelivery.lease_until <= now))),
        ).update({"status": "SENDING", "attempts": old_attempts + 1,
                  "lease_until": now + timedelta(seconds=LEASE_SECONDS),
                  "next_attempt_at": None, "claim_token": token,
                  "updated_at": now}, synchronize_session=False)
        if changed != 1:
            db.rollback()
            return None
        db.add(MissedDoseDeliveryAttempt(delivery_id=delivery_id, attempt_number=old_attempts + 1,
                                          started_at=now, outcome="SENDING"))
        if old_attempts == 0:
            db.add(InteractionLog(schedule_id=occ.schedule_id, elder_id=occ.elder_id,
                                  event_type="alert_sending", response_content=str(row.alert_id), timestamp=now))
        db.commit()
        return token
    except Exception:
        db.rollback()
        logger.exception("Missed dose claim failed delivery_id=%s", delivery_id)
        return None
    finally:
        db.close()


def finish(delivery_id, token, outcome, code, *, session_factory=SessionLocal, now=None):
    now = now or utcnow()
    db = session_factory()
    try:
        row = db.query(MissedDoseDelivery).filter_by(id=delivery_id, claim_token=token).with_for_update().first()
        if not row:
            db.rollback()
            return False
        attempt = db.query(MissedDoseDeliveryAttempt).filter_by(
            delivery_id=delivery_id, attempt_number=row.attempts).first()
        attempt.outcome, attempt.failure_code, attempt.finished_at = outcome, code, now
        row.claim_token, row.lease_until = None, None
        row.failure_code, row.updated_at = code, now
        if outcome == "PROVIDER_ACCEPTED":
            row.accepted_at = now
            row.provider_metadata = "telegram:accepted"
            occ = db.get(MedicationOccurrence, row.occurrence_id)
            db.add(InteractionLog(schedule_id=occ.schedule_id, elder_id=row.patient_id,
                                  event_type="alert_delivered", response_content=str(row.alert_id), timestamp=now))
        if row.status not in ("CAREGIVER_ACKNOWLEDGED", "SUPERSEDED"):
            row.status = outcome
            row.next_attempt_at = (now + timedelta(seconds=30 * 2 ** row.attempts)
                                   if outcome in ("FAILED", "UNKNOWN") and row.attempts < row.max_attempts
                                   else None)
        db.commit()
        return outcome == "PROVIDER_ACCEPTED"
    except Exception:
        db.rollback()
        logger.exception("Missed dose result persistence failed delivery_id=%s", delivery_id)
        return False
    finally:
        db.close()


async def deliver(delivery_id, *, session_factory=SessionLocal, now=None, sender=None):
    token = claim(delivery_id, session_factory=session_factory, now=now)
    if not token:
        return False
    db = session_factory()
    try:
        row = db.get(MissedDoseDelivery, delivery_id)
        occ = db.get(MedicationOccurrence, row.occurrence_id)
        if not eligible(db, occ, now or utcnow()) or row.status != "SENDING" or row.claim_token != token:
            finish(delivery_id, token, "SUPERSEDED", "OCCURRENCE_INELIGIBLE",
                   session_factory=session_factory, now=now)
            return False
        payload = "Medication reminder was not acknowledged. Please check on your family member."
    finally:
        db.close()
    outcome, code = "FAILED", "PROVIDER_REJECTED_OR_UNCONFIGURED"
    try:
        if await asyncio.wait_for((sender or send_telegram_alert)(payload, raise_on_unknown=True), timeout=12):
            outcome, code = "PROVIDER_ACCEPTED", None
    except (asyncio.TimeoutError, TimeoutError, TelegramDeliveryUnknown):
        outcome, code = "UNKNOWN", "TIMEOUT"
    except Exception as exc:
        outcome, code = "UNKNOWN", type(exc).__name__
    return finish(delivery_id, token, outcome, code, session_factory=session_factory, now=now)


def recover_pending(*, session_factory=SessionLocal, now=None, sender=None):
    now = now or utcnow()
    db = session_factory()
    try:
        expired = db.query(MissedDoseDelivery).filter(
            MissedDoseDelivery.status == "SENDING", MissedDoseDelivery.lease_until <= now,
            MissedDoseDelivery.attempts >= MissedDoseDelivery.max_attempts).all()
        for row in expired:
            row.status, row.failure_code, row.lease_until = "UNKNOWN", "LEASE_EXPIRED", None
            attempt = db.query(MissedDoseDeliveryAttempt).filter_by(
                delivery_id=row.id, attempt_number=row.attempts).first()
            if attempt and attempt.outcome == "SENDING":
                attempt.outcome, attempt.failure_code, attempt.finished_at = "UNKNOWN", "LEASE_EXPIRED", now
        db.commit()
        ids = [id for (id,) in db.query(MissedDoseDelivery.id).filter(
            MissedDoseDelivery.attempts < MissedDoseDelivery.max_attempts,
            or_(MissedDoseDelivery.status.in_(("PENDING", "FAILED", "UNKNOWN"))
                & (MissedDoseDelivery.next_attempt_at <= now),
                (MissedDoseDelivery.status == "SENDING") & (MissedDoseDelivery.lease_until <= now)),
        ).all()]
    finally:
        db.close()
    for delivery_id in ids:
        asyncio.run(deliver(delivery_id, session_factory=session_factory, now=now, sender=sender))


def acknowledge_occurrence(db, occurrence_id, now=None):
    row = db.query(MissedDoseDelivery).filter_by(occurrence_id=occurrence_id).with_for_update().first()
    if row and row.status not in ("PROVIDER_ACCEPTED", "CAREGIVER_ACKNOWLEDGED"):
        row.status, row.next_attempt_at = "SUPERSEDED", None
        row.failure_code = "MEDICATION_ACKNOWLEDGED"


def scan_legacy(*, session_factory=SessionLocal, now=None, no_response_minutes=15):
    """Legacy reminders are eligible only when tied to a verified occurrence."""
    now = now or utcnow()
    db = session_factory()
    try:
        reminders = db.query(InteractionLog).filter(
            InteractionLog.event_type == "reminder_sent",
            InteractionLog.timestamp <= now - timedelta(minutes=no_response_minutes),
            InteractionLog.timestamp >= now - timedelta(hours=3),
        ).all()
        ids = set()
        for reminder in reminders:
            acknowledged = db.query(InteractionLog.id).filter(
                InteractionLog.schedule_id == reminder.schedule_id,
                InteractionLog.event_type == "user_responded",
                InteractionLog.timestamp >= reminder.timestamp,
            ).first()
            if acknowledged:
                orphan = db.query(InteractionLog).filter(
                    InteractionLog.schedule_id == reminder.schedule_id,
                    InteractionLog.event_type == "alert",
                    InteractionLog.timestamp >= reminder.timestamp,
                ).first()
                if orphan and not db.query(InteractionLog.id).filter(
                    InteractionLog.event_type.in_(("alert_sending", "alert_delivered", "alert_superseded")),
                    InteractionLog.response_content == str(orphan.id),
                ).first():
                    db.add(InteractionLog(schedule_id=reminder.schedule_id,
                                          elder_id=reminder.elder_id,
                                          event_type="alert_superseded",
                                          response_content=str(orphan.id), timestamp=now))
                continue
            rows = db.query(MedicationOccurrence.id).filter(
                MedicationOccurrence.schedule_id == reminder.schedule_id,
                MedicationOccurrence.elder_id == reminder.elder_id,
                MedicationOccurrence.status == OccurrenceStatus.TRIGGERED,
                MedicationOccurrence.timezone_verified.is_(True),
                MedicationOccurrence.triggered_at >= reminder.timestamp - timedelta(minutes=1),
                MedicationOccurrence.triggered_at <= reminder.timestamp + timedelta(minutes=1),
            ).all()
            ids.update(row.id for row in rows)
        db.commit()
    finally:
        db.close()
    for occurrence_id in ids:
        ensure_delivery(occurrence_id, session_factory=session_factory, now=now)


def scan_and_recover(*, session_factory=SessionLocal, now=None, no_response_minutes=15, sender=None):
    now = now or utcnow()
    db = session_factory()
    try:
        ids = [row.id for row in db.query(MedicationOccurrence.id).filter(
            MedicationOccurrence.status == OccurrenceStatus.TRIGGERED,
            MedicationOccurrence.timezone_verified.is_(True),
            MedicationOccurrence.triggered_at <= now - timedelta(minutes=no_response_minutes),
            MedicationOccurrence.triggered_at >= now - timedelta(hours=3),
        ).all()]
        db.commit()
    finally:
        db.close()
    for occurrence_id in ids:
        ensure_delivery(occurrence_id, session_factory=session_factory, now=now)
    scan_legacy(session_factory=session_factory, now=now, no_response_minutes=no_response_minutes)
    recover_pending(session_factory=session_factory, now=now, sender=sender)
