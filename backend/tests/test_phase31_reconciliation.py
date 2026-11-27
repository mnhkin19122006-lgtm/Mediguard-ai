from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import patch
import os
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
import app.models  # noqa: F401 - load all foreign-key targets
from app.models.delivery import ReminderDelivery, DeliveryStatus
from app.models.interaction_log import InteractionLog, EventType
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.schedule import Schedule
from app.models.user import User, Role
from app.services.legacy_occurrence_reconciliation import inspect_schedule, apply_reviewed_occurrence
from app.services.occurrence_service import synchronize_occurrences_for_schedule_change
from app.core import scheduler_service
from app.services import occurrence_service


@pytest.fixture
def scenario(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'phase31.db').as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    with Session() as db:
        elder = User(username="elder_" + uuid4().hex, full_name="Synthetic Elder",
                     hashed_password="unused", role=Role.ELDER, timezone="Asia/Ho_Chi_Minh")
        caregiver = User(username="cg_" + uuid4().hex, full_name="Synthetic Caregiver",
                         hashed_password="unused", role=Role.CAREGIVER)
        db.add_all([elder, caregiver])
        db.flush()
        schedule = Schedule(elder_id=elder.id, verified_by=caregiver.id,
                            time_period="Morning", target_time="08:00")
        db.add(schedule)
        db.commit()
        ids = elder.id, schedule.id
    yield Session, ids
    engine.dispose()


def add_occurrence(db, elder_id, schedule_id, at, *, verified=False, status=OccurrenceStatus.PENDING,
                   delivery=None):
    occ = MedicationOccurrence(elder_id=elder_id, schedule_id=schedule_id,
                               scheduled_at_utc=at, status=status,
                               timezone_verified=verified)
    db.add(occ)
    db.flush()
    if delivery:
        db.add(ReminderDelivery(occurrence_id=occ.id, status=delivery))
    db.commit()
    return occ.id


def test_dry_run_and_explicit_legacy_correction_are_idempotent(scenario):
    Session, (elder_id, schedule_id) = scenario
    local_day = date(2030, 1, 2)
    old = datetime(2030, 1, 2, 8)
    now = datetime(2030, 1, 1, 0)
    with Session() as db:
        old_id = add_occurrence(db, elder_id, schedule_id, old)
        report = inspect_schedule(db, schedule_id, now=now)
        assert report == [{"occurrence_id": old_id, "old_utc": old.isoformat(),
                           "status": "PENDING", "timezone": "Asia/Ho_Chi_Minh",
                           "classification": "REVIEWABLE_LEGACY_PATTERN",
                           "proposed_utc": "2030-01-02T01:00:00", "local_date": "2030-01-02"}]
        assert db.query(MedicationOccurrence).count() == 1
    with Session() as db:  # simulates process restart
        result = apply_reviewed_occurrence(db, old_id, schedule_id=schedule_id,
            expected_old_utc=old, confirmed_local_date=local_day,
            confirmed_timezone="Asia/Ho_Chi_Minh", now=now)
        assert result["status"] == "LEGACY_TIME_CORRECTED"
        original = db.get(MedicationOccurrence, old_id)
        assert original.scheduled_at_utc == old
        assert original.status == OccurrenceStatus.SUPERSEDED
        corrected = db.query(MedicationOccurrence).filter_by(
            schedule_id=schedule_id, scheduled_at_utc=datetime(2030, 1, 2, 1)).one()
        assert corrected.timezone_verified and corrected.status == OccurrenceStatus.PENDING
        assert db.query(InteractionLog).filter_by(event_type=EventType.OCCURRENCE_RECONCILED).count() == 1
    with Session() as db:
        assert apply_reviewed_occurrence(db, old_id, schedule_id=schedule_id,
            expected_old_utc=old, confirmed_local_date=local_day,
            confirmed_timezone="Asia/Ho_Chi_Minh", now=now)["status"] == "ALREADY_RECONCILED"
        assert db.query(MedicationOccurrence).count() == 2


def test_ambiguous_or_active_legacy_records_require_manual_review(scenario, monkeypatch):
    Session, (elder_id, schedule_id) = scenario
    now = datetime(2030, 1, 1)
    with Session() as db:
        ambiguous = add_occurrence(db, elder_id, schedule_id, datetime(2030, 1, 2, 9))
        delivered = add_occurrence(db, elder_id, schedule_id, datetime(2030, 1, 3, 8),
                                   status=OccurrenceStatus.TRIGGERED, delivery=DeliveryStatus.DELIVERED)
        report = inspect_schedule(db, schedule_id, now=now)
        assert [r["classification"] for r in report] == [
            "AMBIGUOUS_SCHEDULE_PROVENANCE", "MANUAL_REVIEW_HISTORY"]
        with pytest.raises(ValueError):
            apply_reviewed_occurrence(db, ambiguous, schedule_id=schedule_id,
                expected_old_utc=datetime(2030, 1, 2, 9), confirmed_local_date=date(2030, 1, 2),
                confirmed_timezone="Asia/Ho_Chi_Minh", now=now)
        assert db.get(ReminderDelivery, 1).status == DeliveryStatus.DELIVERED
        assert db.get(MedicationOccurrence, delivered).status == OccurrenceStatus.TRIGGERED
        elder = db.get(User, elder_id)
        elder.timezone = None
        db.commit()
        monkeypatch.delenv("MEDIGUARD_DEFAULT_TIMEZONE", raising=False)
        assert all(r["classification"] == "MISSING_TIMEZONE" for r in inspect_schedule(db, schedule_id, now=now))


def test_review_can_verify_already_correct_utc_without_rewriting_history(scenario):
    Session, (elder_id, schedule_id) = scenario
    now = datetime(2030, 1, 1)
    with Session() as db:
        db.get(User, elder_id).timezone = "UTC"
        db.commit()
        old = datetime(2030, 1, 2, 8)
        old_id = add_occurrence(db, elder_id, schedule_id, old)
        result = apply_reviewed_occurrence(db, old_id, schedule_id=schedule_id,
            expected_old_utc=old, confirmed_local_date=old.date(),
            confirmed_timezone="UTC", now=now)
        assert result["status"] == "LEGACY_TIME_VERIFIED"
        assert db.get(MedicationOccurrence, old_id).scheduled_at_utc == old
        assert db.query(MedicationOccurrence).count() == 1
    with Session() as db:
        assert apply_reviewed_occurrence(db, old_id, schedule_id=schedule_id,
            expected_old_utc=old, confirmed_local_date=old.date(),
            confirmed_timezone="UTC", now=now)["status"] == "ALREADY_RECONCILED"


def test_schedule_edit_preserves_delivery_and_ack_history(scenario):
    Session, (elder_id, schedule_id) = scenario
    tomorrow = datetime.now(timezone.utc).date() + timedelta(days=2)
    old_at = datetime.combine(tomorrow, datetime.min.time()).replace(hour=1)
    with Session() as db:
        pending_id = add_occurrence(db, elder_id, schedule_id, old_at, verified=True)
        triggered_id = add_occurrence(db, elder_id, schedule_id, old_at + timedelta(days=1),
            verified=True, status=OccurrenceStatus.TRIGGERED, delivery=DeliveryStatus.DELIVERED)
        ack_id = add_occurrence(db, elder_id, schedule_id, old_at + timedelta(days=2),
            verified=True, status=OccurrenceStatus.ACKNOWLEDGED)
        sch = db.get(Schedule, schedule_id)
        sch.target_time = "10:00"
        db.commit()
        synchronize_occurrences_for_schedule_change(db, schedule_id)
        assert db.get(MedicationOccurrence, pending_id).status == OccurrenceStatus.SUPERSEDED
        assert db.get(MedicationOccurrence, triggered_id).status == OccurrenceStatus.SUPERSEDED
        assert db.get(ReminderDelivery, 1).status == DeliveryStatus.DELIVERED
        assert db.get(ReminderDelivery, 1).occurrence_id == triggered_id
        assert db.get(MedicationOccurrence, ack_id).status == OccurrenceStatus.ACKNOWLEDGED
        assert db.query(MedicationOccurrence).filter_by(
            schedule_id=schedule_id, scheduled_at_utc=old_at + timedelta(hours=2)).one().status == OccurrenceStatus.PENDING
        before = db.query(InteractionLog).filter_by(event_type=EventType.OCCURRENCE_RECONCILED).count()
        synchronize_occurrences_for_schedule_change(db, schedule_id)
        assert db.query(InteractionLog).filter_by(event_type=EventType.OCCURRENCE_RECONCILED).count() == before


def test_legacy_occurrence_cannot_be_dispatched(scenario, monkeypatch):
    Session, (elder_id, schedule_id) = scenario
    due = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=2)
    with Session() as db:
        old_id = add_occurrence(db, elder_id, schedule_id, due, verified=False)
    monkeypatch.setattr(scheduler_service, "_new_session", Session)
    with patch("app.api.websocket.broadcast_sync") as broadcast:
        scheduler_service.dispatch_reminders()
    with Session() as db:
        assert db.get(MedicationOccurrence, old_id).status == OccurrenceStatus.PENDING
        assert db.query(ReminderDelivery).count() == 0
    broadcast.assert_not_called()


def test_schedule_sync_failure_rolls_back_all_transitions(scenario, monkeypatch):
    Session, (elder_id, schedule_id) = scenario
    future = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)
    with Session() as db:
        old_id = add_occurrence(db, elder_id, schedule_id, future, verified=True,
                                status=OccurrenceStatus.TRIGGERED, delivery=DeliveryStatus.SENDING)
        db.get(Schedule, schedule_id).target_time = "10:00"
        db.commit()
        def fail(*_args, **_kwargs):
            raise RuntimeError("injected generation failure")
        monkeypatch.setattr(occurrence_service, "ensure_rolling_occurrences", fail)
        with pytest.raises(RuntimeError, match="injected"):
            synchronize_occurrences_for_schedule_change(db, schedule_id)
    with Session() as db:
        assert db.get(MedicationOccurrence, old_id).status == OccurrenceStatus.TRIGGERED
        assert db.query(ReminderDelivery).one().status == DeliveryStatus.SENDING
        assert db.query(InteractionLog).filter_by(event_type=EventType.OCCURRENCE_RECONCILED).count() == 0


def test_edit_after_dispatch_stops_retry_without_second_same_day_dose(scenario):
    Session, (elder_id, schedule_id) = scenario
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with Session() as db:
        old_id = add_occurrence(db, elder_id, schedule_id, now - timedelta(minutes=10),
            verified=True, status=OccurrenceStatus.TRIGGERED, delivery=DeliveryStatus.SENDING)
        db.get(Schedule, schedule_id).target_time = "10:00"
        db.commit()
        synchronize_occurrences_for_schedule_change(db, schedule_id)
        assert db.get(MedicationOccurrence, old_id).status == OccurrenceStatus.SUPERSEDED
        assert db.query(ReminderDelivery).one().status == DeliveryStatus.SUPERCEDED
        old_local_day = (now - timedelta(minutes=10)).replace(tzinfo=timezone.utc).astimezone(
            ZoneInfo("Asia/Ho_Chi_Minh")).date()
        assert not [row for row in db.query(MedicationOccurrence).filter_by(schedule_id=schedule_id).all()
                    if row.status == OccurrenceStatus.PENDING and
                    row.scheduled_at_utc.replace(tzinfo=timezone.utc).astimezone(
                        ZoneInfo("Asia/Ho_Chi_Minh")).date() == old_local_day]


def test_superseded_delivery_is_not_retried(scenario, monkeypatch):
    Session, (elder_id, schedule_id) = scenario
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with Session() as db:
        old_id = add_occurrence(db, elder_id, schedule_id, now - timedelta(minutes=10),
            verified=True, status=OccurrenceStatus.TRIGGERED, delivery=DeliveryStatus.PENDING)
        db.get(Schedule, schedule_id).target_time = "10:00"
        db.commit()
        synchronize_occurrences_for_schedule_change(db, schedule_id)
        assert db.get(MedicationOccurrence, old_id).status == OccurrenceStatus.SUPERSEDED
    monkeypatch.setattr(scheduler_service, "_new_session", Session)
    monkeypatch.setattr(scheduler_service.websocket_api.manager, "active_connections", {object(): "synthetic"})
    with patch("app.api.websocket.broadcast_sync") as broadcast:
        scheduler_service.retry_unacknowledged_deliveries()
    broadcast.assert_not_called()


def test_e13_migration_quarantines_populated_legacy_occurrence(tmp_path):
    db_path = tmp_path / "legacy.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path.as_posix()}"}
    backend_dir = Path(__file__).resolve().parents[1]
    script = """
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
import os
cfg = Config('alembic.ini')
command.upgrade(cfg, 'e12_patient_timezone')
engine = create_engine(os.environ['DATABASE_URL'])
with engine.begin() as c:
    # Current initial migration imports today's model; remove the new column
    # to reproduce an actual pre-e13 deployed table before populating it.
    c.exec_driver_sql('ALTER TABLE medication_occurrences DROP COLUMN timezone_verified')
    c.execute(text("INSERT INTO users (id, username, full_name, hashed_password, role, is_active, created_at) VALUES (1,'e','E','x','ELDER',1,'2030-01-01'), (2,'c','C','x','CAREGIVER',1,'2030-01-01')"))
    c.execute(text("INSERT INTO schedules (id, elder_id, time_period, target_time, is_active, verified_by, verified_at) VALUES (1,1,'Morning','08:00',1,2,'2030-01-01')"))
    c.execute(text("INSERT INTO medication_occurrences (id, schedule_id, elder_id, scheduled_at_utc, status) VALUES (1,1,1,'2030-01-02 08:00:00','PENDING')"))
engine.dispose()
command.upgrade(cfg, 'head')
with create_engine(os.environ['DATABASE_URL']).connect() as c:
    row = c.execute(text('SELECT scheduled_at_utc, timezone_verified FROM medication_occurrences WHERE id=1')).one()
    assert str(row[0]).startswith('2030-01-02 08:00:00') and row[1] == 0, row
"""
    result = subprocess.run([sys.executable, "-c", script], cwd=backend_dir, env=env,
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, result.stderr
