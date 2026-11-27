import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.core import scheduler_service
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.interaction_log import InteractionLog
from app.models.missed_dose_delivery import MissedDoseDelivery, MissedDoseDeliveryAttempt
from app.services import missed_dose_delivery as service
from app.api.logs import missed_dose_delivery_review

NOW = datetime(2030, 1, 2, 12, 0)


@pytest.fixture
def scenario(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'missed.db').as_posix()}",
                           connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    elder = User(username="missed_elder", full_name="Test Elder", hashed_password="x", role=Role.ELDER)
    caregiver = User(username="missed_caregiver", full_name="Test Caregiver", hashed_password="x", role=Role.CAREGIVER)
    db.add_all([elder, caregiver])
    db.flush()
    schedules = [Schedule(elder_id=elder.id, verified_by=caregiver.id, time_period=period,
                          target_time=target) for period, target in (("Morning", "08:00"), ("Evening", "20:00"))]
    db.add_all(schedules)
    db.flush()
    occurrences = [MedicationOccurrence(schedule_id=s.id, elder_id=elder.id,
                   scheduled_at_utc=NOW - timedelta(hours=1), triggered_at=NOW - timedelta(minutes=30),
                   timezone_verified=True, status=OccurrenceStatus.TRIGGERED) for s in schedules]
    db.add_all(occurrences)
    db.commit()
    ids = [o.id for o in occurrences]
    db.close()
    yield Session, ids
    engine.dispose()


def rows(Session):
    db = Session()
    try:
        return [(r.id, r.status, r.attempts, r.next_attempt_at, r.accepted_at, r.acknowledged_at)
                for r in db.query(MissedDoseDelivery).order_by(MissedDoseDelivery.id).all()]
    finally:
        db.close()


def watcher(Session, provider, now=NOW):
    with patch.object(scheduler_service, "SessionLocal", Session), \
         patch.object(scheduler_service, "_get_utc_now", return_value=now), \
         patch.object(scheduler_service, "send_telegram_alert", provider):
        scheduler_service.check_unresponsive_elders()


def test_failure_retry_backoff_and_success(scenario):
    Session, _ = scenario
    provider = AsyncMock(side_effect=[False, False, True, True])
    watcher(Session, provider)
    assert len(rows(Session)) == 2
    assert all(r[1] == "FAILED" and r[2] == 1 for r in rows(Session))
    # A new connection after process restart reads the persisted retry schedule.
    db = Session()
    db.bind.dispose()
    db.close()
    watcher(Session, provider, NOW + timedelta(seconds=59))
    assert provider.await_count == 2
    watcher(Session, provider, NOW + timedelta(seconds=60))
    assert all(r[1] == "PROVIDER_ACCEPTED" and r[2] == 2 and r[4] for r in rows(Session))
    assert all(r[5] is None for r in rows(Session))
    assert provider.await_count == 4


def test_exception_timeout_and_attempt_limit(scenario):
    Session, ids = scenario
    db = Session()
    db.get(MedicationOccurrence, ids[1]).status = OccurrenceStatus.SUPERSEDED
    db.commit()
    db.close()
    watcher(Session, AsyncMock(side_effect=RuntimeError("synthetic")))
    assert len(rows(Session)) == 1 and rows(Session)[0][1] == "UNKNOWN"
    provider = AsyncMock(side_effect=asyncio.TimeoutError)
    watcher(Session, provider, NOW + timedelta(seconds=60))
    watcher(Session, provider, NOW + timedelta(seconds=180))
    assert rows(Session)[0][1:3] == ("UNKNOWN", 3)
    watcher(Session, provider, NOW + timedelta(hours=1))
    assert provider.await_count == 2
    db = Session()
    assert db.query(MissedDoseDeliveryAttempt).count() == 3
    assert db.query(MissedDoseDelivery).filter_by(status="UNKNOWN", next_attempt_at=None).count() == 1
    operator = User(username="operator", full_name="Operator", hashed_password="x", role=Role.ADMIN)
    assert len(missed_dose_delivery_review(current_user=operator, db=db)) == 1
    db.close()


def test_claim_recovery_and_ack(scenario):
    Session, ids = scenario
    delivery_id = service.ensure_delivery(ids[0], session_factory=Session, now=NOW)
    token = service.claim(delivery_id, session_factory=Session, now=NOW)
    assert token and service.claim(delivery_id, session_factory=Session, now=NOW) is None
    assert service.claim(delivery_id, session_factory=Session, now=NOW + timedelta(seconds=46))
    db = Session()
    occ = db.get(MedicationOccurrence, ids[0])
    occ.status, occ.acknowledged_at = OccurrenceStatus.ACKNOWLEDGED, NOW
    service.acknowledge_occurrence(db, ids[0], NOW)
    db.commit()
    db.close()
    watcher(Session, AsyncMock(return_value=True), NOW + timedelta(minutes=2))
    assert rows(Session)[0][1] == "SUPERSEDED"


def test_legacy_and_modern_share_alert(scenario):
    Session, ids = scenario
    db = Session()
    occ = db.get(MedicationOccurrence, ids[0])
    db.add(InteractionLog(schedule_id=occ.schedule_id, elder_id=occ.elder_id,
                          event_type="reminder_sent", timestamp=occ.triggered_at))
    db.commit()
    db.close()
    provider = AsyncMock(return_value=False)
    watcher(Session, provider)
    db = Session()
    assert db.query(MissedDoseDelivery).count() == 2
    assert db.query(InteractionLog).filter_by(event_type="alert").count() == 2
    db.close()


def test_unverified_excluded(scenario):
    Session, ids = scenario
    db = Session()
    db.get(MedicationOccurrence, ids[0]).timezone_verified = False
    db.commit()
    db.close()
    watcher(Session, AsyncMock(return_value=True))
    assert len(rows(Session)) == 1


def test_two_local_day_doses_remain_independent(scenario):
    Session, ids = scenario
    db = Session()
    for occurrence_id, hour in zip(ids, (8, 20)):
        occ = db.get(MedicationOccurrence, occurrence_id)
        occ.scheduled_at_utc = datetime(2030, 1, 2, hour)
        occ.triggered_at = datetime(2030, 1, 2, hour)
    db.commit()
    db.close()
    provider = AsyncMock(return_value=True)
    watcher(Session, provider, datetime(2030, 1, 2, 8, 20))
    assert len(rows(Session)) == 1
    watcher(Session, provider, datetime(2030, 1, 2, 20, 20))
    assert len(rows(Session)) == 2
    assert all(row[1] == "PROVIDER_ACCEPTED" for row in rows(Session))
    assert provider.await_count == 2
