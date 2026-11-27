
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timedelta, timezone
import asyncio
import logging
from app.config import NO_RESPONSE_MINUTES
from app.database import SessionLocal
from app.models.schedule import Schedule
from app.models.interaction_log import InteractionLog
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.delivery import ReminderDelivery, DeliveryStatus
from app.models.user import User, Role
from app.core.notifier import send_telegram_alert
from app.core.occurrence_lock import begin_occurrence_write
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from app.api import websocket as websocket_api
from app.services.occurrence_service import ensure_rolling_occurrences
from app.services.emergency_delivery import recover_pending
from app.services.medication_time import patient_zone, patient_today, local_day_bounds_utc, local_to_utc

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()

def _get_utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _new_session():
    db = SessionLocal()
    # Some callers inject a session factory; always work with a Session instance.
    return db() if callable(db) and not hasattr(db, "query") else db

def reconcile_all_occurrences():
    """
    Reconciliation job: Đảm bảo tất cả người cao tuổi đều có occurrence cho ngày hôm nay.
    Chạy khi khởi động và định kỳ.
    """
    db = _new_session()
    try:
        elders = db.query(User).filter(User.role == Role.ELDER, User.is_active == True).all()
        for elder in elders:
            try:
                ensure_rolling_occurrences(db, elder.id)
            except ValueError as exc:
                db.rollback()
                logger.error("Occurrence reconciliation skipped elder_id=%s: %s", elder.id, exc)
        db.commit()
        logger.info("[Scheduler] Reconciliation completed for all elders.")
    except Exception as e:
        logger.error(f"Error during occurrence reconciliation: {e}")
    finally:
        db.close()

def dispatch_reminders():
    """
    Automatic Reminder Dispatcher:
    1. Finds pending occurrences that are due.
    2. Claims them as TRIGGERED.
    3. Broadcasts 'incoming_call' to Kiosk.
    """
    db = _new_session()
    try:
        now = _get_utc_now()

        # A newly created active schedule may not have been reconciled yet.
        missing = db.query(Schedule).filter(Schedule.is_active.is_(True)).all()
        elders_to_reconcile = set()
        for schedule in missing:
            exists = db.query(MedicationOccurrence.id).filter(
                MedicationOccurrence.schedule_id == schedule.id
            ).first()
            if not exists:
                elders_to_reconcile.add(schedule.elder_id)
        for elder_id in elders_to_reconcile:
            try:
                ensure_rolling_occurrences(db, elder_id)
            except ValueError as exc:
                db.rollback()
                logger.error("Reminder reconciliation skipped elder_id=%s: %s", elder_id, exc)
        db.commit()

        # 1. Catch-up Logic: Find all PENDING occurrences that are overdue
        # We define a "safe" window for catch-up (e.g., last 24 hours) to avoid flood
        catch_up_limit = now - timedelta(hours=24)

        pending_due = db.query(MedicationOccurrence).join(
            Schedule, MedicationOccurrence.schedule_id == Schedule.id
        ).filter(
            MedicationOccurrence.status == OccurrenceStatus.PENDING,
            MedicationOccurrence.timezone_verified.is_(True),
            Schedule.is_active.is_(True),
            MedicationOccurrence.scheduled_at_utc <= now,
            MedicationOccurrence.scheduled_at_utc >= catch_up_limit
        ).all()

        for occ in pending_due:
            try:
                begin_occurrence_write(db)

                current_occ = db.query(MedicationOccurrence).filter_by(id=occ.id).with_for_update().first()
                if not current_occ or current_occ.status != OccurrenceStatus.PENDING or not current_occ.timezone_verified:
                    db.rollback()
                    continue
                schedule_active = db.query(Schedule.is_active).filter_by(id=current_occ.schedule_id).scalar()
                if not schedule_active:
                    db.rollback()
                    continue

                current_occ.status = OccurrenceStatus.TRIGGERED
                current_occ.triggered_at = _get_utc_now()
                delivery = ReminderDelivery(occurrence_id=current_occ.id, status=DeliveryStatus.PENDING)
                db.add(delivery)
                db.commit()

                sch = db.query(Schedule).get(current_occ.schedule_id)
                if not sch:
                    continue

                payload = {
                    "delivery_id": delivery.id,
                    "elder_id": current_occ.elder_id,
                    "schedule_id": sch.id,
                    "scheduled_time": sch.target_time,
                    "time_period": sch.time_period,
                    "timestamp": _get_utc_now().isoformat(),
                    "call_type": "AUTOMATIC_REMINDER",
                }

                websocket_api.broadcast_sync("incoming_call", payload)
                logger.info(f"[Dispatcher] Triggered reminder for Elder {current_occ.elder_id}, Schedule {sch.id}")

            except OperationalError as ex:
                db.rollback()
                logger.warning(f"SQLite busy during dispatch for occurrence {occ.id}: {ex}")
            except Exception as e:
                db.rollback()
                logger.error(f"Error dispatching occurrence {occ.id}: {e}")

    except Exception as e:
        logger.error(f"Critical error in dispatch_reminders: {e}")
    finally:
        db.close()


def retry_unacknowledged_deliveries():
    """Resend due reminder events until the elder client acknowledges receipt."""
    if not websocket_api.manager.active_connections:
        return
    db = _new_session()
    try:
        now = _get_utc_now()
        pending = db.query(ReminderDelivery, MedicationOccurrence, Schedule).join(
            MedicationOccurrence, ReminderDelivery.occurrence_id == MedicationOccurrence.id
        ).join(Schedule, MedicationOccurrence.schedule_id == Schedule.id).filter(
            ReminderDelivery.status.in_([DeliveryStatus.PENDING, DeliveryStatus.SENDING]),
            MedicationOccurrence.status == OccurrenceStatus.TRIGGERED,
            MedicationOccurrence.timezone_verified.is_(True),
            Schedule.is_active.is_(True),
            MedicationOccurrence.scheduled_at_utc >= now - timedelta(hours=24),
            (ReminderDelivery.last_attempt_at.is_(None)) |
            (ReminderDelivery.last_attempt_at <= now - timedelta(minutes=1)),
        ).all()
        delivery_ids = [delivery.id for delivery, _, _ in pending]
        db.commit()
        for delivery_id in delivery_ids:
            begin_occurrence_write(db)
            delivery = db.query(ReminderDelivery).filter_by(id=delivery_id).with_for_update().first()
            occurrence = (db.query(MedicationOccurrence).filter_by(id=delivery.occurrence_id)
                          .with_for_update().first()) if delivery else None
            schedule = db.query(Schedule).filter_by(id=occurrence.schedule_id).first() if occurrence else None
            if (not delivery or not occurrence or not schedule or not schedule.is_active or
                delivery.status not in (DeliveryStatus.PENDING, DeliveryStatus.SENDING) or
                occurrence.status != OccurrenceStatus.TRIGGERED or not occurrence.timezone_verified):
                db.rollback()
                continue
            delivery.status = DeliveryStatus.SENDING
            delivery.last_attempt_at = now
            delivery.retry_count += 1
            websocket_api.broadcast_sync("incoming_call", {
                "delivery_id": delivery.id, "elder_id": occurrence.elder_id,
                "schedule_id": schedule.id, "scheduled_time": schedule.target_time,
                "time_period": schedule.time_period, "call_type": "AUTOMATIC_REMINDER",
            })
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not retry reminder deliveries")
    finally:
        db.close()

def check_unresponsive_elders():
    """Enqueue eligible occurrence alerts and drain due retry work."""
    from app.services.missed_dose_delivery import scan_and_recover
    scan_and_recover(session_factory=lambda: _new_session(), now=_get_utc_now(),
                     no_response_minutes=NO_RESPONSE_MINUTES, sender=send_telegram_alert)


def _check_legacy_reminder_logs():
    """Compatibility entry point for verified occurrence linked reminders."""
    from app.services.missed_dose_delivery import scan_legacy, recover_pending as recover_missed
    now = _get_utc_now()
    scan_legacy(session_factory=lambda: _new_session(), now=now,
                no_response_minutes=NO_RESPONSE_MINUTES)
    recover_missed(session_factory=lambda: _new_session(), now=now, sender=send_telegram_alert)

def check_and_trigger_scheduled_ai_calls():
    """Compatibility path for schedules created before occurrence records existed."""
    db = _new_session()
    try:
        now = _get_utc_now()
        for schedule in db.query(Schedule).filter(Schedule.is_active.is_(True)).all():
            try:
                elder = db.query(User).filter_by(id=schedule.elder_id).first()
                local_day = patient_today(elder, now)
                day_start, day_end = local_day_bounds_utc(local_day, patient_zone(elder))
                due = local_to_utc(local_day, schedule.target_time, patient_zone(elder))
                if due > now:
                    continue
                db.commit()
                begin_occurrence_write(db)
                unverified = db.query(MedicationOccurrence.id).filter(
                    MedicationOccurrence.schedule_id == schedule.id,
                    MedicationOccurrence.timezone_verified.is_(False),
                    MedicationOccurrence.status.in_([OccurrenceStatus.PENDING, OccurrenceStatus.TRIGGERED]),
                    MedicationOccurrence.scheduled_at_utc >= day_start - timedelta(days=1),
                    MedicationOccurrence.scheduled_at_utc < day_end + timedelta(days=1),
                ).first()
                if unverified:
                    logger.warning("Legacy medication occurrence needs review for schedule_id=%s", schedule.id)
                    db.rollback()
                    continue
                prior = db.query(InteractionLog.id).filter(
                    InteractionLog.schedule_id == schedule.id,
                    InteractionLog.event_type.in_(["reminder_sent", "user_responded"]),
                    InteractionLog.timestamp >= day_start,
                    InteractionLog.timestamp < day_end,
                ).first()
                if prior:
                    db.rollback()
                    continue
                db.add(InteractionLog(
                    schedule_id=schedule.id, elder_id=schedule.elder_id,
                    event_type="reminder_sent", timestamp=now,
                ))
                db.commit()
                websocket_api.broadcast_sync("incoming_call", {
                    "elder_id": schedule.elder_id, "schedule_id": schedule.id,
                    "time_period": schedule.time_period, "scheduled_time": schedule.target_time,
                    "call_type": "AUTOMATIC_REMINDER", "timestamp": now.isoformat(),
                })
            except OperationalError as exc:
                db.rollback()
                logger.warning("Không thể phát lịch: %s", type(exc).__name__)
    finally:
        db.close()

def start_scheduler():
    if not scheduler.running:
        reconcile_all_occurrences()
        scheduler.add_job(recover_pending, 'interval', seconds=30, id="emergency_delivery_recovery",
                          max_instances=1, coalesce=True)
        scheduler.add_job(recover_pending, 'date', id="emergency_delivery_startup")
        from app.services.missed_dose_delivery import recover_pending as recover_missed
        scheduler.add_job(recover_missed, 'interval', seconds=30, id="missed_dose_recovery",
                          max_instances=1, coalesce=True)
        scheduler.add_job(recover_missed, 'date', id="missed_dose_startup")
        scheduler.add_job(reconcile_all_occurrences, 'interval', hours=1, id="occurrence_reconciler")
        scheduler.add_job(dispatch_reminders, 'interval', minutes=1, id="reminder_dispatcher")
        scheduler.add_job(retry_unacknowledged_deliveries, 'interval', minutes=1, id="reminder_delivery_retry")
        scheduler.add_job(check_unresponsive_elders, 'interval', minutes=1, id="unresponsive_watcher")
        scheduler.start()
        logger.info("Scheduler Service started with Automatic Reminder Dispatcher.")

def shutdown_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
