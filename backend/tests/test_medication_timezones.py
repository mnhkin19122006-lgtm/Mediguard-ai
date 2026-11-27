from datetime import date, datetime, timezone
from types import SimpleNamespace
import pytest
from app.services.medication_time import patient_zone, local_to_utc, local_day_bounds_utc, patient_today
from app.services.occurrence_service import generate_occurrences_for_date
from app.database import SessionLocal
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from uuid import uuid4
from app.core import scheduler_service


def test_vietnam_local_dose_becomes_correct_utc_instant():
    zone = patient_zone(SimpleNamespace(timezone="Asia/Ho_Chi_Minh"))
    assert local_to_utc(date(2030, 1, 2), "08:00", zone) == datetime(2030, 1, 2, 1)
    assert local_to_utc(date(2030, 1, 2), "00:30", zone) == datetime(2030, 1, 1, 17, 30)
    assert patient_today(SimpleNamespace(timezone="Asia/Ho_Chi_Minh"),
                         datetime(2030, 1, 1, 18, tzinfo=timezone.utc)) == date(2030, 1, 2)


def test_different_timezones_and_dst_policy():
    ny = patient_zone(SimpleNamespace(timezone="America/New_York"))
    assert local_to_utc(date(2030, 11, 3), "01:30", ny) == datetime(2030, 11, 3, 5, 30)
    assert local_to_utc(date(2030, 3, 10), "02:30", ny) == datetime(2030, 3, 10, 7)
    start, end = local_day_bounds_utc(date(2030, 3, 10), ny)
    assert end - start != __import__('datetime').timedelta(hours=24)


def test_missing_or_invalid_timezone_rejected(monkeypatch):
    monkeypatch.delenv("MEDIGUARD_DEFAULT_TIMEZONE", raising=False)
    with pytest.raises(ValueError): patient_zone(SimpleNamespace(timezone=None))
    with pytest.raises(ValueError): patient_zone(SimpleNamespace(timezone="Mars/Nowhere"))


def test_occurrence_generation_is_local_and_idempotent():
    db = SessionLocal()
    elder = db.query(User).filter_by(id=1).one()
    old_zone = elder.timezone
    schedule = Schedule(elder_id=1, verified_by=2, time_period="TZ" + uuid4().hex[:8], target_time="00:30")
    try:
        elder.timezone = "Asia/Ho_Chi_Minh"
        db.add(schedule)
        db.commit()
        assert generate_occurrences_for_date(db, 1, date(2030, 1, 2)) >= 1
        assert generate_occurrences_for_date(db, 1, date(2030, 1, 2)) == 0
        occurrence = db.query(MedicationOccurrence).filter_by(schedule_id=schedule.id).one()
        assert occurrence.scheduled_at_utc == datetime(2030, 1, 1, 17, 30)
        occurrence.status = OccurrenceStatus.ACKNOWLEDGED
        db.commit()
        assert generate_occurrences_for_date(db, 1, date(2030, 1, 2)) == 0
        assert occurrence.status == OccurrenceStatus.ACKNOWLEDGED
    finally:
        db.delete(schedule)
        elder.timezone = old_zone
        db.commit()
        db.close()


def test_missing_timezone_on_one_elder_does_not_stop_other_reconciliation(monkeypatch):
    db = SessionLocal()
    elder = User(username="tz_" + uuid4().hex, full_name="Synthetic Elder",
                 hashed_password="unused", role=Role.ELDER, timezone="UTC")
    db.add(elder)
    db.commit()
    ids = [row.id for row in db.query(User).filter(
        User.role == Role.ELDER, User.is_active.is_(True)).all()]
    processed = []

    def generate_for_elder(_db, elder_id):
        processed.append(elder_id)
        if elder_id == ids[0]:
            raise ValueError("Patient timezone is required")

    monkeypatch.setattr(scheduler_service, "ensure_rolling_occurrences", generate_for_elder)
    try:
        scheduler_service.reconcile_all_occurrences()
        assert set(ids).issubset(set(processed))
    finally:
        db.delete(elder)
        db.commit()
        db.close()
