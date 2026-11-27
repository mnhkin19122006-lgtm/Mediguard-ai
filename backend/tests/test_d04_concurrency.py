
import pytest
import asyncio
import threading
import os
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.interaction_log import InteractionLog
from app.models.schedule import Schedule
from app.models.user import User, Role
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.core import scheduler_service as scheduler

# Use a file-based SQLite DB for real concurrency and multi-connection support
# We will use pytest's tmp_path to ensure isolation
@pytest.fixture
def db_setup(tmp_path):
    db_file = tmp_path / "test_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30}
    )
    Session = sessionmaker(bind=engine)
    Base.metadata.create_all(engine)
    return Session, engine

def create_scenario(Session):
    session = Session()
    elder = User(username="elder1", full_name="Elder 1", hashed_password="pw", role=Role.ELDER)
    cg = User(username="cg1", full_name="Caregiver 1", hashed_password="pw", role=Role.CAREGIVER)
    session.add_all([elder, cg])
    session.commit()

    sch = Schedule(elder_id=elder.id, time_period="Sáng", target_time="08:00", verified_by=cg.id)
    session.add(sch)
    session.flush()
    trigger = datetime.utcnow() - timedelta(minutes=20)
    session.add(MedicationOccurrence(schedule_id=sch.id, elder_id=elder.id,
                                     scheduled_at_utc=trigger, triggered_at=trigger,
                                     timezone_verified=True, status=OccurrenceStatus.TRIGGERED))
    session.commit()

    elder_id = elder.id
    sch_id = sch.id
    # Explicitly detach or fetch values before closing session to avoid DetachedInstanceError
    session.close()
    return elder_id, sch_id

def get_log_count(Session, event_type, schedule_id=None):
    session = Session()
    query = session.query(InteractionLog).filter_by(event_type=event_type)
    if schedule_id:
        query = query.filter_by(schedule_id=schedule_id)
    count = query.count()
    session.close()
    return count

# D04-T01: ACK commit before alert => no new alert
def test_D04_T01_ack_before_alert(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    session = Session()
    # Create reminder
    reminder = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="reminder_sent",
                              timestamp=datetime.utcnow() - timedelta(minutes=20))
    session.add(reminder)
    session.commit()

    # ACK comes in first
    ack = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="user_responded", timestamp=datetime.utcnow())
    session.add(ack)
    session.commit()
    session.close()

    # Run watcher
    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock) as send:
            scheduler.check_unresponsive_elders()
            send.assert_not_awaited()

    assert get_log_count(Session, "alert", sch_id) == 0

# D04-T06: Concurrent ACK and Alerts
def test_D04_T06_concurrent_ack_and_alerts(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    session = Session()
    # Create reminder
    reminder = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="reminder_sent",
                              timestamp=datetime.utcnow() - timedelta(minutes=20))
    session.add(reminder)
    session.commit()
    session.close()

    # Mock send_telegram_alert to be slow
    async def slow_send(*args, **kwargs):
        await asyncio.sleep(0.1)
        return True

    with patch("app.core.scheduler_service.send_telegram_alert", side_effect=slow_send), \
         patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        def run_watcher():
            scheduler.check_unresponsive_elders()

        # Run 5 concurrent watcher instances
        threads = [threading.Thread(target=run_watcher) for _ in range(5)]
        for t in threads: t.start()
        for t in threads: t.join()

    # Only one alert should be created and delivered
    assert get_log_count(Session, "alert", sch_id) == 1
    assert get_log_count(Session, "alert_delivered", sch_id) == 1

# D04-T21: Duplicate alert prevention
def test_D04_T21_duplicate_alert_prevention(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    session = Session()
    reminder = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="reminder_sent",
                              timestamp=datetime.utcnow() - timedelta(minutes=20))
    session.add(reminder)
    session.commit()
    session.close()

    with patch("app.core.scheduler_service.send_telegram_alert", new_callable=AsyncMock, return_value=True):
        with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
            scheduler.check_unresponsive_elders()
            scheduler.check_unresponsive_elders()

    assert get_log_count(Session, "alert", sch_id) == 1

# D04-T23: Alert superseded by ACK
def test_D04_T23_alert_superseded_by_ack(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    session = Session()
    reminder = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="reminder_sent",
                              timestamp=datetime.utcnow() - timedelta(minutes=20))
    session.add(reminder)
    session.commit()

    # Step 1: Manually create the alert log as if watcher just did it
    alert_log = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="alert", timestamp=datetime.utcnow())
    session.add(alert_log)
    session.commit()

    # Step 2: ACK arrives
    ack = InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="user_responded", timestamp=datetime.utcnow())
    session.add(ack)
    session.commit()
    session.close()

    # Step 3: Watcher re-check logic
    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        async def trigger_ack_and_send(*args, **kwargs):
            # Simulate ACK arriving exactly when telegram is being sent
            s = Session()
            s.add(InteractionLog(schedule_id=sch_id, elder_id=elder_id, event_type="user_responded", timestamp=datetime.utcnow()))
            s.commit()
            s.close()
            return True

        with patch("app.core.scheduler_service.send_telegram_alert", side_effect=trigger_ack_and_send):
            scheduler.check_unresponsive_elders()

    assert get_log_count(Session, "alert_superseded", sch_id) >= 1
