"""Review and explicitly correct one pre-timezone medication occurrence.

Never called at startup. Dry-run is read-only; apply needs an operator's
confirmed occurrence ID, old UTC instant, patient timezone, and local date.
"""
import argparse
import json
from datetime import date, datetime, timezone

from app.core.occurrence_lock import begin_occurrence_write
from app.models.interaction_log import InteractionLog, EventType
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.schedule import Schedule
from app.models.user import User
from app.services.medication_time import patient_zone, local_to_utc
from app.services.occurrence_service import record_occurrence_transition


def inspect_schedule(db, schedule_id, now=None):
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    schedule = db.query(Schedule).filter_by(id=schedule_id).first()
    if schedule is None:
        raise ValueError("Schedule not found")
    elder = db.query(User).filter_by(id=schedule.elder_id).first()
    try:
        zone = patient_zone(elder)
    except ValueError:
        zone = None
    rows = db.query(MedicationOccurrence).filter(
        MedicationOccurrence.schedule_id == schedule_id,
        MedicationOccurrence.scheduled_at_utc >= now,
        MedicationOccurrence.timezone_verified.is_(False),
    ).order_by(MedicationOccurrence.id).all()
    report = []
    for occ in rows:
        item = {"occurrence_id": occ.id, "old_utc": occ.scheduled_at_utc.isoformat(),
                "status": occ.status.value, "timezone": zone.key if zone else None}
        if zone is None:
            item["classification"] = "MISSING_TIMEZONE"
        elif occ.status != OccurrenceStatus.PENDING or occ.delivery is not None:
            item["classification"] = "MANUAL_REVIEW_HISTORY"
        elif occ.scheduled_at_utc.strftime("%H:%M") != schedule.target_time:
            item["classification"] = "AMBIGUOUS_SCHEDULE_PROVENANCE"
        else:
            local_day = occ.scheduled_at_utc.date()
            expected = local_to_utc(local_day, schedule.target_time, zone)
            item.update(classification="REVIEWABLE_LEGACY_PATTERN",
                        proposed_utc=expected.isoformat(), local_date=local_day.isoformat())
        report.append(item)
    return report


def apply_reviewed_occurrence(db, occurrence_id, *, schedule_id, expected_old_utc,
                              confirmed_local_date, confirmed_timezone, now=None):
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    begin_occurrence_write(db)
    try:
        occ = db.query(MedicationOccurrence).filter_by(id=occurrence_id).with_for_update().first()
        if occ is None:
            raise ValueError("Occurrence not found")
        if occ.schedule_id != schedule_id:
            raise ValueError("Occurrence does not belong to confirmed schedule")
        previous_review = db.query(InteractionLog.id).filter(
            InteractionLog.event_type == EventType.OCCURRENCE_RECONCILED,
            InteractionLog.response_content == str(occ.id),
            InteractionLog.device_action.in_(["LEGACY_TIME_CORRECTED", "LEGACY_TIME_VERIFIED"]),
        ).first()
        if previous_review and (occ.status == OccurrenceStatus.SUPERSEDED or occ.timezone_verified):
            db.rollback()
            return {"status": "ALREADY_RECONCILED", "occurrence_id": occurrence_id}
        sch = db.query(Schedule).filter_by(id=occ.schedule_id).with_for_update().first()
        elder = db.query(User).filter_by(id=occ.elder_id).first()
        zone = patient_zone(elder)
        if zone.key != confirmed_timezone or not sch.is_active:
            raise ValueError("Timezone or schedule changed; review again")
        if occ.timezone_verified or occ.status != OccurrenceStatus.PENDING or occ.delivery is not None:
            raise ValueError("Occurrence has activity or is already verified; manual review required")
        if occ.scheduled_at_utc != expected_old_utc or occ.scheduled_at_utc < now:
            raise ValueError("Occurrence changed or is historical; review again")
        if (occ.scheduled_at_utc.date() != confirmed_local_date or
                occ.scheduled_at_utc.strftime("%H:%M") != sch.target_time):
            raise ValueError("Legacy local date or schedule time is ambiguous")
        corrected = local_to_utc(confirmed_local_date, sch.target_time, zone)
        if corrected < now:
            raise ValueError("Corrected occurrence would be historical")
        old_status, old_time = occ.status, occ.scheduled_at_utc
        if corrected == old_time:
            occ.timezone_verified = True
            reason = "LEGACY_TIME_VERIFIED"
        else:
            existing = db.query(MedicationOccurrence).filter_by(
                schedule_id=sch.id, scheduled_at_utc=corrected).with_for_update().first()
            if existing is not None and (not existing.timezone_verified or
                                         existing.status == OccurrenceStatus.SUPERSEDED):
                raise ValueError("Corrected timestamp conflicts with another unverified occurrence")
            occ.status = OccurrenceStatus.SUPERSEDED
            reason = "LEGACY_TIME_CORRECTED"
            if existing is None:
                db.add(MedicationOccurrence(
                    schedule_id=sch.id, elder_id=occ.elder_id,
                    scheduled_at_utc=corrected, status=OccurrenceStatus.PENDING,
                    timezone_verified=True))
        record_occurrence_transition(db, occ, old_status=old_status, old_time=old_time,
                                     new_time=corrected, reason=reason)
        db.commit()
        return {"status": reason, "occurrence_id": occurrence_id,
                "old_utc": old_time.isoformat(), "new_utc": corrected.isoformat()}
    except Exception:
        db.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schedule-id", type=int, required=True)
    parser.add_argument("--apply-occurrence-id", type=int)
    parser.add_argument("--expected-old-utc")
    parser.add_argument("--confirmed-local-date")
    parser.add_argument("--confirmed-timezone")
    args = parser.parse_args()
    from app.database import SessionLocal
    with SessionLocal() as db:
        if args.apply_occurrence_id is None:
            print(json.dumps(inspect_schedule(db, args.schedule_id), indent=2))
            return
        if not all((args.expected_old_utc, args.confirmed_local_date, args.confirmed_timezone)):
            parser.error("Apply requires old UTC, confirmed local date, and confirmed timezone")
        result = apply_reviewed_occurrence(
            db, args.apply_occurrence_id, schedule_id=args.schedule_id,
            expected_old_utc=datetime.fromisoformat(args.expected_old_utc),
            confirmed_local_date=date.fromisoformat(args.confirmed_local_date),
            confirmed_timezone=args.confirmed_timezone,
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
