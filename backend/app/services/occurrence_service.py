
from datetime import datetime, timedelta, timezone
import json
import logging
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.delivery import DeliveryStatus
from app.models.interaction_log import InteractionLog, EventType
from app.models.user import User
from app.core.occurrence_lock import begin_occurrence_write
from app.services.medication_time import patient_zone, patient_today, local_to_utc

logger = logging.getLogger(__name__)

def _get_utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def record_occurrence_transition(db, occ, *, old_status, old_time, reason, new_time=None,
                                 delivery_old_status=None):
    db.add(InteractionLog(
        schedule_id=occ.schedule_id, elder_id=occ.elder_id,
        event_type=EventType.OCCURRENCE_RECONCILED,
        response_content=str(occ.id), device_action=reason,
        notes=json.dumps({"occurrence_id": occ.id, "old_status": old_status.value,
                          "new_status": occ.status.value,
                          "old_scheduled_at_utc": old_time.isoformat(),
                          "new_scheduled_at_utc": (new_time or occ.scheduled_at_utc).isoformat(),
                          "reason": reason,
                          "delivery_id": occ.delivery.id if occ.delivery else None,
                          "delivery_old_status": delivery_old_status.value if delivery_old_status else None,
                          "delivery_new_status": occ.delivery.status.value if occ.delivery else None},
                         sort_keys=True), timestamp=_get_utc_now(),
    ))

def generate_occurrences_for_date(db: Session, elder_id: int, target_date: datetime = None, *, commit=True):
    """
    Sinh các MedicationOccurrence cho một người cao tuổi trong một ngày cụ thể.
    Nếu target_date là None, mặc định là ngày hôm nay.
    """
    elder = db.query(User).filter_by(id=elder_id).first()
    zone = patient_zone(elder)
    if target_date is None:
        target_date = patient_today(elder)
    elif isinstance(target_date, datetime):
        target_date = target_date.date()

    # 1. Lấy tất cả lịch active của elder
    schedules = db.query(Schedule).filter(
        Schedule.elder_id == elder_id,
        Schedule.is_active == True
    ).all()

    created_count = 0
    for sch in schedules:
        # Tính toán thời điểm chính xác trong ngày target_date
        # target_time có dạng "HH:mm"
        scheduled_at = local_to_utc(target_date, sch.target_time, zone)

        # A dose already dispatched or acknowledged on this local day is not
        # recreated at a new hour by a later schedule edit.
        prior_activity = db.query(MedicationOccurrence).filter(
            MedicationOccurrence.schedule_id == sch.id,
            MedicationOccurrence.scheduled_at_utc >= local_to_utc(target_date, "00:00", zone),
            MedicationOccurrence.scheduled_at_utc < local_to_utc(target_date + timedelta(days=1), "00:00", zone),
        ).all()
        if any(row.timezone_verified and (row.status == OccurrenceStatus.ACKNOWLEDGED or
                                          row.acknowledged_at is not None or row.delivery is not None)
               for row in prior_activity):
            continue

        # Kiểm tra xem occurrence đã tồn tại chưa (UniqueConstraint bảo vệ)
        exists = db.query(MedicationOccurrence).filter(
            MedicationOccurrence.schedule_id == sch.id,
            MedicationOccurrence.scheduled_at_utc == scheduled_at
        ).first()

        if exists and not exists.timezone_verified:
            logger.warning("Medication occurrence id=%s needs timezone provenance review", exists.id)
            continue
        if exists and exists.status == OccurrenceStatus.SUPERSEDED:
            if exists.delivery is not None:
                raise ValueError(f"Occurrence {exists.id} has delivery history; manual review required")
            old_status = exists.status
            exists.status = OccurrenceStatus.PENDING
            record_occurrence_transition(db, exists, old_status=old_status,
                                         old_time=exists.scheduled_at_utc, reason="REACTIVATED_UNSENT")
        elif not exists:
            occ = MedicationOccurrence(
                schedule_id=sch.id,
                elder_id=elder_id,
                scheduled_at_utc=scheduled_at,
                timezone_verified=True,
                status=OccurrenceStatus.PENDING
            )
            db.add(occ)
            created_count += 1

    if commit:
        db.commit()
    else:
        db.flush()
    return created_count

def ensure_rolling_occurrences(db: Session, elder_id: int, days_horizon: int = 7, *, commit=True):
    """
    Đảm bảo các occurrence được sinh trước cho n ngày tới (Rolling Horizon).
    """
    elder = db.query(User).filter_by(id=elder_id).first()
    today = patient_today(elder)
    total_created = 0
    for i in range(days_horizon):
        target_date = today + timedelta(days=i)
        total_created += generate_occurrences_for_date(db, elder_id, target_date, commit=False)

    if commit:
        db.commit()

    return total_created

def synchronize_occurrences_for_schedule_change(db: Session, schedule_id: int):
    """
    Khi lịch bị thay đổi (giờ, trạng thái active), cần cập nhật các occurrence tương lai.
    """
    begin_occurrence_write(db)
    sch = db.query(Schedule).filter_by(id=schedule_id).with_for_update().first()
    if not sch:
        db.rollback()
        return

    # Supersede eligible future rows while retaining occurrence and delivery history.
    now = _get_utc_now()
    elder = db.query(User).filter_by(id=sch.elder_id).first()
    zone = patient_zone(elder)
    future = db.query(MedicationOccurrence).filter(
        MedicationOccurrence.schedule_id == schedule_id,
        or_(and_(MedicationOccurrence.status == OccurrenceStatus.PENDING,
                MedicationOccurrence.scheduled_at_utc >= now),
            and_(MedicationOccurrence.status == OccurrenceStatus.TRIGGERED,
                MedicationOccurrence.scheduled_at_utc >= now - timedelta(hours=24)))
    ).with_for_update().all()
    for occ in future:
        if not occ.timezone_verified:
            # A pre-migration row has unknown provenance. The dispatcher
            # quarantines it until an operator reviews its local date.
            continue
        local_day = occ.scheduled_at_utc.replace(tzinfo=timezone.utc).astimezone(zone).date()
        expected = local_to_utc(local_day, sch.target_time, zone)
        if sch.is_active and occ.scheduled_at_utc == expected:
            continue
        old_status = occ.status
        occ.status = OccurrenceStatus.SUPERSEDED
        old_delivery_status = occ.delivery.status if occ.delivery else None
        if occ.delivery and occ.delivery.status in (DeliveryStatus.PENDING, DeliveryStatus.SENDING):
            occ.delivery.status = DeliveryStatus.SUPERCEDED
        record_occurrence_transition(db, occ, old_status=old_status,
                                     old_time=occ.scheduled_at_utc, reason="SCHEDULE_CHANGED",
                                     delivery_old_status=old_delivery_status)

    try:
        ensure_rolling_occurrences(db, sch.elder_id, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
