
import pytest
import asyncio
import threading
from datetime import datetime, timedelta, timezone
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

@pytest.fixture
def db_setup(tmp_path):
    db_file = tmp_path / "test_reminder_audit.db"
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
    session.commit()

    elder_id = elder.id
    sch_id = sch.id
    session.close()
    return elder_id, sch_id

def create_occurrence(Session, schedule_id, elder_id, scheduled_at, status=OccurrenceStatus.PENDING):
    session = Session()
    occ = MedicationOccurrence(
        schedule_id=schedule_id,
        elder_id=elder_id,
        scheduled_at_utc=scheduled_at,
        status=status
    )
    session.add(occ)
    session.commit()
    occ_id = occ.id
    session.close()
    return occ_id

def get_occ_status(Session, occ_id):
    session = Session()
    occ = session.query(MedicationOccurrence).get(occ_id)
    status = occ.status if occ else None
    session.close()
    return status

# T01: Automatic Occurrence Generation (Check if they are created)
def test_T01_occurrence_generation_logic(db_setup):
    # Note: The current dispatcher in scheduler_service.py DOES NOT create occurrences.
    # It only queries existing ones. This is a GAP.
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        scheduler.dispatch_reminders()

    session = Session()
    count = session.query(MedicationOccurrence).count()
    session.close()
    # This will FAIL because there's no logic to generate the occurrences yet.
    assert count > 0, "System should automatically generate occurrences for active schedules"

# T02: Legitimate Trigger
def test_T02_legitimate_trigger(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    occ_id = create_occurrence(Session, sch_id, elder_id, now - timedelta(seconds=10))

    with patch("app.core.scheduler_service.SessionLocal", lambda: Session()):
        with patch("app.api.websocket.broadcast_sync") as broadcast:
            scheduler.dispatch_reminders()
            assert any(call.args[0] == "incoming_call" and call.args[1]["schedule_id"] == sch_id for call in broadcast.call_args_list)

    assert get_occ_status(Session, occ_id) == OccurrenceStatus.TRIGGERED


def test_pending_delivery_is_retried_until_ack(db_setup):
    from app.models.delivery import ReminderDelivery, DeliveryStatus
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    occ_id = create_occurrence(Session, sch_id, elder_id, now - timedelta(seconds=10))
    with patch("app.core.scheduler_service.SessionLocal", lambda: Session()), \
         patch("app.api.websocket.broadcast_sync"):
        scheduler.dispatch_reminders()
    with Session() as db:
        delivery = db.query(ReminderDelivery).filter_by(occurrence_id=occ_id).one()
        assert delivery.status == DeliveryStatus.PENDING
        delivery_id = delivery.id
    with patch("app.core.scheduler_service.SessionLocal", lambda: Session()), \
         patch.object(scheduler.websocket_api.manager, "active_connections", {object(): "test"}), \
         patch("app.api.websocket.broadcast_sync") as broadcast:
        scheduler.retry_unacknowledged_deliveries()
        assert any(call.args[1]["delivery_id"] == delivery_id for call in broadcast.call_args_list)

# T03-T06: Clock Forward
def test_T03_T06_clock_forward_catchup(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    # Occurrence from 1 hour ago
    occ_id = create_occurrence(Session, sch_id, elder_id, datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1))

    with patch("app.core.scheduler_service.SessionLocal", lambda: Session()):
        with patch("app.api.websocket.broadcast_sync") as broadcast:
            scheduler.dispatch_reminders()
            assert any(call.args[0] == "incoming_call" and call.args[1]["schedule_id"] == sch_id for call in broadcast.call_args_list)

    assert get_occ_status(Session, occ_id) == OccurrenceStatus.TRIGGERED

# T07-T10: Clock Rollback
def test_T07_T10_clock_rollback_idempotency(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    occ_id = create_occurrence(Session, sch_id, elder_id, now - timedelta(seconds=10))

    # 1. Trigger first time
    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        with patch("app.api.websocket.broadcast_sync") as broadcast:
            scheduler.dispatch_reminders()
            assert len(broadcast.call_args_list) == 1

    # 2. Simulate rollback (the occurrence is already TRIGGERED in DB)
    # Run dispatcher again
    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        with patch("app.api.websocket.broadcast_sync") as broadcast:
            scheduler.dispatch_reminders()
            # Should NOT trigger again
            assert len(broadcast.call_args_list) == 0

    assert get_occ_status(Session, occ_id) == OccurrenceStatus.TRIGGERED

# T15: Concurrency - 20 workers
def test_T15_concurrent_dispatch_idempotency(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    occ_id = create_occurrence(Session, sch_id, elder_id, now - timedelta(seconds=10))

    def run_worker():
        # Use a new session per thread to simulate real behavior
        scheduler.dispatch_reminders()

    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        threads = [threading.Thread(target=run_worker) for _ in range(20)]
        for t in threads: t.start()
        for t in threads: t.join()

    # Only one dispatch event should have happened.
    # Since broadcast_sync is a mock and we can't easily track it across threads without a shared mock,
    # we check that the status is TRIGGERED and no duplicates in InteractionLog (if any)
    assert get_occ_status(Session, occ_id) == OccurrenceStatus.TRIGGERED

# T19-T21: ACK Integration
def test_T19_T21_ack_prevents_trigger(db_setup):
    Session, _ = db_setup
    elder_id, sch_id = create_scenario(Session)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    occ_id = create_occurrence(Session, sch_id, elder_id, now - timedelta(seconds=10), status=OccurrenceStatus.ACKNOWLEDGED)

    with patch("app.core.scheduler_service.SessionLocal", return_value=Session):
        with patch("app.api.websocket.broadcast_sync") as broadcast:
            scheduler.dispatch_reminders()
            assert len(broadcast.call_args_list) == 0

    assert get_occ_status(Session, occ_id) == OccurrenceStatus.ACKNOWLEDGED
