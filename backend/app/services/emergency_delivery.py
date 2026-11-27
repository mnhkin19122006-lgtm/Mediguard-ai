"""Durable provider acceptance tracking for symptom and emergency alerts."""

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import or_

from app.database import SessionLocal
from app.models.emergency_delivery import EmergencyDelivery, EmergencyDeliveryAttempt
from app.models.symptom_log import SymptomLog
from app.core.notifier import send_telegram_alert, TelegramDeliveryUnknown
from app.api.websocket import broadcast_sync

logger = logging.getLogger(__name__)
LEASE_SECONDS = 45
MAX_ATTEMPTS = 3


def enqueue(db, symptom: SymptomLog, telegram_text: str, zalo_text: str = ""):
    """Call before committing the symptom transaction."""
    db.flush()
    db.add(EmergencyDelivery(symptom_id=symptom.id, channel="telegram", payload=telegram_text,
                             status="PENDING", next_attempt_at=datetime.utcnow(), max_attempts=MAX_ATTEMPTS))
    if zalo_text:
        # Text alerts have no verified Zalo integration; preserve the failure as evidence.
        db.add(EmergencyDelivery(symptom_id=symptom.id, channel="zalo", payload=zalo_text,
                                 status="FAILED", failure_code="UNSUPPORTED_ZALO_TEXT",
                                 max_attempts=0))
    symptom.caregiver_notified = False
    symptom.notification_status = "PENDING"


def _aggregate(db, symptom_id):
    symptom = db.query(SymptomLog).filter_by(id=symptom_id).first()
    if not symptom:
        return
    deliveries = db.query(EmergencyDelivery).filter_by(symptom_id=symptom_id).all()
    if symptom.caregiver_confirmed:
        symptom.notification_status = "CAREGIVER_ACKNOWLEDGED"
    elif any(d.status == "PROVIDER_ACCEPTED" for d in deliveries):
        symptom.notification_status = "PROVIDER_ACCEPTED"
    elif any(d.status == "SENDING" for d in deliveries):
        symptom.notification_status = "SENDING"
    elif any(d.status == "PENDING" for d in deliveries):
        symptom.notification_status = "PENDING"
    elif any(d.status == "UNKNOWN" for d in deliveries):
        symptom.notification_status = "UNKNOWN"
    else:
        symptom.notification_status = "FAILED"
    # Legacy field means provider accepted at least one channel, never caregiver receipt.
    symptom.caregiver_notified = any(d.status == "PROVIDER_ACCEPTED" for d in deliveries)


async def deliver(delivery_id: int, session_factory=SessionLocal):
    """Claim atomically; stale leases are recovered by the polling job."""
    db = session_factory()
    now = datetime.utcnow()
    try:
        claimed = db.query(EmergencyDelivery).filter(
            EmergencyDelivery.id == delivery_id,
            EmergencyDelivery.channel == "telegram",
            EmergencyDelivery.attempts < EmergencyDelivery.max_attempts,
            or_(
                (EmergencyDelivery.status.in_(["PENDING", "FAILED", "UNKNOWN"]) &
                 EmergencyDelivery.next_attempt_at <= now),
                (EmergencyDelivery.status == "SENDING") & (EmergencyDelivery.lease_until <= now),
            ),
        ).update({
            EmergencyDelivery.status: "SENDING",
            EmergencyDelivery.attempts: EmergencyDelivery.attempts + 1,
            EmergencyDelivery.lease_until: now + timedelta(seconds=LEASE_SECONDS),
            EmergencyDelivery.next_attempt_at: None,
        }, synchronize_session=False)
        if not claimed:
            db.rollback()
            return False
        delivery = db.query(EmergencyDelivery).populate_existing().filter_by(id=delivery_id).first()
        attempt = EmergencyDeliveryAttempt(delivery_id=delivery.id, attempt_number=delivery.attempts)
        db.add(attempt)
        _aggregate(db, delivery.symptom_id)
        db.commit()
        symptom_id, payload, attempt_id = delivery.symptom_id, delivery.payload, attempt.id
    except Exception:
        db.rollback()
        logger.exception("Emergency delivery claim failed id=%s", delivery_id)
        return False
    finally:
        db.close()

    outcome, code = "FAILED", "PROVIDER_REJECTED_OR_UNCONFIGURED"
    try:
        accepted = await asyncio.wait_for(send_telegram_alert(payload, raise_on_unknown=True), timeout=12)
        if accepted:
            outcome, code = "PROVIDER_ACCEPTED", None
    except (asyncio.TimeoutError, TimeoutError, TelegramDeliveryUnknown):
        outcome, code = "UNKNOWN", "TIMEOUT"
    except Exception as exc:
        outcome, code = "UNKNOWN", type(exc).__name__

    db = session_factory()
    try:
        delivery = db.query(EmergencyDelivery).filter_by(id=delivery_id).first()
        attempt = db.query(EmergencyDeliveryAttempt).filter_by(id=attempt_id).first()
        attempt.finished_at = datetime.utcnow()
        attempt.outcome, attempt.failure_code = outcome, code
        delivery.status, delivery.failure_code = outcome, code
        delivery.lease_until = None
        if outcome == "PROVIDER_ACCEPTED":
            delivery.accepted_at = datetime.utcnow()
        elif delivery.attempts < delivery.max_attempts:
            delivery.next_attempt_at = datetime.utcnow() + timedelta(seconds=2 ** delivery.attempts * 30)
        _aggregate(db, symptom_id)
        db.commit()
        try:
            symptom = db.query(SymptomLog).filter_by(id=symptom_id).first()
            broadcast_sync("emergency_delivery_updated", {
                "elder_id": symptom.elder_id, "symptom_id": symptom_id,
                "notification_status": symptom.notification_status,
            })
        except Exception:
            logger.warning("Emergency delivery status broadcast failed id=%s", delivery_id)
        logger.info("Emergency delivery id=%s channel=telegram status=%s attempt=%s code=%s",
                    delivery_id, outcome, delivery.attempts, code)
        return outcome == "PROVIDER_ACCEPTED"
    except Exception:
        db.rollback()
        logger.exception("Emergency delivery result persistence failed id=%s", delivery_id)
        return False
    finally:
        db.close()


async def dispatch_for_symptom(symptom_id: int):
    db = SessionLocal()
    try:
        ids = [row.id for row in db.query(EmergencyDelivery.id).filter_by(
            symptom_id=symptom_id, channel="telegram").all()]
    finally:
        db.close()
    for delivery_id in ids:
        await deliver(delivery_id)


def recover_pending():
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        stale_exhausted = db.query(EmergencyDelivery).filter(
            EmergencyDelivery.status == "SENDING",
            EmergencyDelivery.lease_until <= now,
            EmergencyDelivery.attempts >= EmergencyDelivery.max_attempts,
        ).all()
        for delivery in stale_exhausted:
            delivery.status = "UNKNOWN"
            delivery.failure_code = "PROCESS_INTERRUPTED"
            delivery.lease_until = None
            attempt = db.query(EmergencyDeliveryAttempt).filter_by(
                delivery_id=delivery.id, attempt_number=delivery.attempts).first()
            if attempt and attempt.outcome == "SENDING":
                attempt.outcome = "UNKNOWN"
                attempt.failure_code = "PROCESS_INTERRUPTED"
                attempt.finished_at = now
            _aggregate(db, delivery.symptom_id)
        db.commit()
        ids = [row.id for row in db.query(EmergencyDelivery.id).filter(
            EmergencyDelivery.channel == "telegram",
            EmergencyDelivery.attempts < EmergencyDelivery.max_attempts,
            or_(
                (EmergencyDelivery.status.in_(["PENDING", "FAILED", "UNKNOWN"]) &
                 (EmergencyDelivery.next_attempt_at <= now)),
                ((EmergencyDelivery.status == "SENDING") & (EmergencyDelivery.lease_until <= now)),
            ),
        ).all()]
    finally:
        db.close()
    for delivery_id in ids:
        asyncio.run(deliver(delivery_id))


def acknowledge(db, symptom_id: int):
    now = datetime.utcnow()
    for delivery in db.query(EmergencyDelivery).filter_by(symptom_id=symptom_id).all():
        delivery.acknowledged_at = now
    _aggregate(db, symptom_id)
