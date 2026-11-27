"""Independent SQLite connection checks for the ACK/alert decision boundary."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core import scheduler_service as scheduler
from app.database import SessionLocal, engine
from app.models.interaction_log import InteractionLog
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from main import app
from tests.auth_helpers import ELDER_HEADERS


def occurrence(reminder=False):
    db = SessionLocal()
    try:
        schedule = Schedule(elder_id=1, time_period="Race" + uuid4().hex[:12],
                            target_time="12:00", verified_by=2)
        db.add(schedule)
        db.flush()
        if reminder:
            db.add(MedicationOccurrence(
                schedule_id=schedule.id, elder_id=1,
                scheduled_at_utc=datetime.utcnow() - timedelta(minutes=20),
                triggered_at=datetime.utcnow() - timedelta(minutes=20),
                timezone_verified=True, status=OccurrenceStatus.TRIGGERED))
            db.add(InteractionLog(schedule_id=schedule.id, elder_id=1,
                                  event_type="reminder_sent",
                                  timestamp=datetime.utcnow() - timedelta(minutes=20)))
        db.commit()
        return schedule.id
    finally:
        db.close()


def events(schedule_id, event_type):
    with SessionLocal() as db:
        return db.query(InteractionLog).filter_by(
            schedule_id=schedule_id, event_type=event_type
        ).count()


def ack(schedule_id):
    return TestClient(app).post(f"/api/schedules/{schedule_id}/respond",
                                headers=ELDER_HEADERS, json={"response_type": "HEARD"})


def test_T04_twenty_concurrent_acks_commit_only_once():
    schedule_id = occurrence()
    barrier = Barrier(20)

    def worker(_):
        barrier.wait(timeout=15)
        return ack(schedule_id).status_code

    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")) as speech, \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock) as notify, \
         patch("app.api.schedules.broadcast_sync") as broadcast:
        with ThreadPoolExecutor(max_workers=20) as pool:
            statuses = list(pool.map(worker, range(20)))
    assert statuses.count(200) == 1
    assert statuses.count(409) == 19
    assert events(schedule_id, "user_responded") == 1
    assert speech.await_count == notify.await_count == broadcast.call_count == 1


def test_T05_twenty_concurrent_watchers_create_one_alert(monkeypatch):
    schedule_id = occurrence(reminder=True)
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    barrier = Barrier(20)

    def worker(_):
        barrier.wait(timeout=15)
        scheduler.check_unresponsive_elders()

    with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock, return_value=True) as send:
        with ThreadPoolExecutor(max_workers=20) as pool:
            list(pool.map(worker, range(20)))
    assert events(schedule_id, "alert") == 1
    assert events(schedule_id, "alert_sending") == 1
    assert events(schedule_id, "alert_delivered") == 1
    assert send.await_count == 1


def test_T10_committed_ack_survives_connection_restart(monkeypatch):
    schedule_id = occurrence(reminder=True)
    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")), \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock), \
         patch("app.api.schedules.broadcast_sync"):
        assert ack(schedule_id).status_code == 200
    engine.dispose()
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock) as send:
        scheduler.check_unresponsive_elders()
    assert events(schedule_id, "user_responded") == 1
    assert events(schedule_id, "alert") == 0
    send.assert_not_awaited()


def test_T13_ack_marks_unsent_alert_superseded():
    schedule_id = occurrence()
    with SessionLocal() as db:
        db.add(InteractionLog(schedule_id=schedule_id, elder_id=1,
                              event_type="alert", device_action="UNRESPONSIVE_ALERT",
                              timestamp=datetime.utcnow()))
        db.commit()
    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")), \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock), \
         patch("app.api.schedules.broadcast_sync"):
        assert ack(schedule_id).status_code == 200
    assert events(schedule_id, "alert") == 1
    assert events(schedule_id, "alert_superseded") == 1
    assert events(schedule_id, "alert_delivered") == 0


def test_T02_alert_delivered_before_ack_keeps_history(monkeypatch):
    schedule_id = occurrence(reminder=True)
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock, return_value=True) as send:
        scheduler.check_unresponsive_elders()
    assert events(schedule_id, "alert") == 1
    assert events(schedule_id, "alert_delivered") == 1
    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")), \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock), \
         patch("app.api.schedules.broadcast_sync"):
        assert ack(schedule_id).status_code == 200
    assert events(schedule_id, "user_responded") == 1
    assert events(schedule_id, "alert") == 1
    assert events(schedule_id, "alert_delivered") == 1
    assert events(schedule_id, "alert_superseded") == 0
    assert send.await_count == 1


def test_T03_ack_and_watcher_start_together(monkeypatch):
    schedule_id = occurrence(reminder=True)
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    barrier = Barrier(2)

    def run_ack():
        barrier.wait(timeout=10)
        return ack(schedule_id).status_code

    def run_watcher():
        barrier.wait(timeout=10)
        scheduler.check_unresponsive_elders()

    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")), \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock), \
         patch("app.api.schedules.broadcast_sync"), \
         patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock, return_value=True) as send:
        with ThreadPoolExecutor(max_workers=2) as pool:
            ack_future = pool.submit(run_ack)
            watcher_future = pool.submit(run_watcher)
            assert ack_future.result(timeout=15) == 200
            watcher_future.result(timeout=15)
    assert events(schedule_id, "user_responded") == 1
    assert events(schedule_id, "alert") <= 1
    assert send.await_count == events(schedule_id, "alert_delivered")
    if events(schedule_id, "alert"):
        assert events(schedule_id, "alert_superseded") + events(schedule_id, "alert_sending") >= 1


def test_T09_busy_database_returns_retryable_response():
    schedule_id = occurrence()
    connection = engine.connect()
    try:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        response = ack(schedule_id)
        assert response.status_code == 503
        assert events(schedule_id, "user_responded") == 0
    finally:
        connection.rollback()
        connection.close()


def test_T14_ack_changes_only_selected_occurrence():
    first = occurrence()
    second = occurrence()
    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")), \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock), \
         patch("app.api.schedules.broadcast_sync"):
        assert ack(first).status_code == 200
    assert events(first, "user_responded") == 1
    assert events(second, "user_responded") == 0


def test_T16_lost_response_retry_has_no_duplicate_effects():
    schedule_id = occurrence()
    with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock,
               return_value=(None, "Confirmed")) as speech, \
         patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock) as notify, \
         patch("app.api.schedules.broadcast_sync") as broadcast:
        first = ack(schedule_id)
        assert first.status_code == 200
        # Simulate a client that discards the committed response.
        del first
        assert ack(schedule_id).status_code == 409
    assert events(schedule_id, "user_responded") == 1
    assert speech.await_count == notify.await_count == broadcast.call_count == 1


def test_T07_ack_insert_failure_rolls_back_without_side_effects():
    schedule_id = occurrence()
    with engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER c09_test_reject_ack BEFORE INSERT ON interaction_logs
            WHEN NEW.device_action = 'USER_INTAKE_CONFIRM'
            BEGIN SELECT RAISE(ABORT, 'synthetic ack failure'); END""")
    try:
        with patch("app.api.schedules.generate_confirmation_speech", new_callable=AsyncMock) as speech, \
             patch("app.api.schedules.zalo_service.send_pill_report", new_callable=AsyncMock) as notify, \
             patch("app.api.schedules.broadcast_sync") as broadcast:
            response = TestClient(app, raise_server_exceptions=False).post(
                f"/api/schedules/{schedule_id}/respond", headers=ELDER_HEADERS,
                json={"response_type": "HEARD"})
        assert response.status_code == 503
        assert events(schedule_id, "user_responded") == 0
        assert events(schedule_id, "alert_superseded") == 0
        speech.assert_not_awaited()
        notify.assert_not_awaited()
        broadcast.assert_not_called()
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TRIGGER c09_test_reject_ack")


def test_T08_alert_insert_failure_rolls_back_without_delivery(monkeypatch):
    schedule_id = occurrence(reminder=True)
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    with engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER c09_test_reject_alert BEFORE INSERT ON interaction_logs
            WHEN NEW.device_action = 'UNRESPONSIVE_ALERT'
            BEGIN SELECT RAISE(ABORT, 'synthetic alert failure'); END""")
    try:
        with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock) as send:
            scheduler.check_unresponsive_elders()
        assert events(schedule_id, "alert") == 0
        assert events(schedule_id, "alert_sending") == 0
        send.assert_not_awaited()
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TRIGGER c09_test_reject_alert")
