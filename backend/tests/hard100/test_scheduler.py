from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.core import scheduler_service as scheduler
from app.database import SessionLocal
from app.models.interaction_log import InteractionLog
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus


NOW = datetime(2032, 2, 29, 12, 0, 0)


def frozen_clock(now):
    class Clock(datetime):
        @classmethod
        def utcnow(cls):
            return now

        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.replace(tzinfo=tz)

    return Clock


def new_reminder(sent_at, response_at=None):
    db = SessionLocal()
    schedule = Schedule(elder_id=1, time_period="Hard" + uuid4().hex[:10], target_time="12:00", verified_by=2)
    db.add(schedule)
    db.flush()
    db.add(MedicationOccurrence(schedule_id=schedule.id, elder_id=1,
                                scheduled_at_utc=sent_at, triggered_at=sent_at,
                                timezone_verified=True, status=OccurrenceStatus.TRIGGERED))
    db.add(InteractionLog(schedule_id=schedule.id, elder_id=1, event_type="reminder_sent", timestamp=sent_at))
    if response_at:
        db.add(InteractionLog(schedule_id=schedule.id, elder_id=1, event_type="user_responded", timestamp=response_at))
    db.commit()
    schedule_id = schedule.id
    db.close()
    return schedule_id


def alert_count(schedule_id):
    db = SessionLocal()
    try:
        return db.query(InteractionLog).filter_by(schedule_id=schedule_id, event_type="alert").count()
    finally:
        db.close()


def scan(monkeypatch, now=NOW):
    monkeypatch.setattr(scheduler, "datetime", frozen_clock(now))
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock) as send:
        scheduler.check_unresponsive_elders()
    return send


def test_D01_one_second_before_deadline_has_no_alert(monkeypatch):
    case_id = new_reminder(NOW - timedelta(minutes=15) + timedelta(seconds=1))
    send = scan(monkeypatch)
    assert alert_count(case_id) == 0
    send.assert_not_awaited()


def test_D02_exact_deadline_alerts_once(monkeypatch):
    case_id = new_reminder(NOW - timedelta(minutes=15))
    with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock) as send:
        monkeypatch.setattr(scheduler, "datetime", frozen_clock(NOW))
        monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
        scheduler.check_unresponsive_elders()
        scheduler.check_unresponsive_elders()
    assert alert_count(case_id) == 1
    assert send.await_count == 1


def test_D03_last_second_ack_suppresses_alert(monkeypatch):
    sent = NOW - timedelta(minutes=15)
    case_id = new_reminder(sent, NOW - timedelta(seconds=1))
    send = scan(monkeypatch)
    assert alert_count(case_id) == 0
    send.assert_not_awaited()


def ack_between_alert_check_and_commit(monkeypatch):
    # Keep this race fixture outside the dates used by other scheduler suites.
    race_now = datetime(2099, 1, 1, 12, 0, 0)
    schedule_id = new_reminder(race_now - timedelta(minutes=15))
    watcher_db = SessionLocal()
    original_commit = watcher_db.commit
    inserted = []

    def commit_after_ack():
        if not inserted:
            ack_db = SessionLocal()
            try:
                ack_db.add(InteractionLog(
                    schedule_id=schedule_id, elder_id=1, event_type="user_responded",
                    timestamp=race_now - timedelta(seconds=1),
                ))
                ack_db.commit()
                inserted.append(True)
            finally:
                ack_db.close()
        original_commit()

    watcher_db.commit = commit_after_ack
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: watcher_db)
    monkeypatch.setattr(scheduler, "datetime", frozen_clock(race_now))
    monkeypatch.setattr(scheduler, "NO_RESPONSE_MINUTES", 15)
    with patch.object(scheduler, "send_telegram_alert", new_callable=AsyncMock):
        scheduler.check_unresponsive_elders()
    db = SessionLocal()
    try:
        ack_count = db.query(InteractionLog).filter_by(schedule_id=schedule_id, event_type="user_responded").count()
    finally:
        db.close()
    return schedule_id, ack_count, len(inserted)


def test_D04_ack_before_alert_commit_suppresses_alert(monkeypatch, caplog):
    schedule_id, ack_count, insertions = ack_between_alert_check_and_commit(monkeypatch)
    assert ack_count == insertions == 1
    assert "Lỗi trong check_unresponsive_elders" not in caplog.text
    assert alert_count(schedule_id) == 0


def test_D09_leap_day_deadline_arithmetic(monkeypatch):
    after_leap_day = datetime(2032, 3, 1, 0, 0, 0)
    case_id = new_reminder(datetime(2032, 2, 29, 23, 45, 0))
    send = scan(monkeypatch, after_leap_day)
    assert alert_count(case_id) == 1
    send.assert_awaited_once()


def test_D06_sleeping_past_scheduled_minute_still_triggers_call(monkeypatch):
    db = SessionLocal()
    sch = Schedule(elder_id=1, time_period="Missed" + uuid4().hex[:8], target_time="11:59", verified_by=2)
    db.add(sch)
    db.commit()
    schedule_id = sch.id
    db.close()
    monkeypatch.setattr(scheduler, "datetime", frozen_clock(NOW))
    with patch("app.api.websocket.broadcast_sync") as broadcast:
        scheduler.check_and_trigger_scheduled_ai_calls()
    assert any(call.args[0] == "incoming_call" and call.args[1]["schedule_id"] == schedule_id for call in broadcast.call_args_list)


def test_D07_clock_rollback_does_not_repeat_scheduled_call(monkeypatch):
    db = SessionLocal()
    sch = Schedule(elder_id=1, time_period="Rollback" + uuid4().hex[:8], target_time="12:00", verified_by=2)
    db.add(sch)
    db.commit()
    schedule_id = sch.id
    db.close()
    with patch("app.api.websocket.broadcast_sync") as broadcast:
        for now in (NOW, NOW - timedelta(minutes=1), NOW):
            monkeypatch.setattr(scheduler, "datetime", frozen_clock(now))
            scheduler.check_and_trigger_scheduled_ai_calls()
    matching = [call for call in broadcast.call_args_list if call.args[0] == "incoming_call" and call.args[1]["schedule_id"] == schedule_id]
    assert len(matching) == 1


def test_D10_inactive_schedule_does_not_trigger_call(monkeypatch):
    db = SessionLocal()
    sch = Schedule(elder_id=1, time_period="Cancel" + uuid4().hex[:8], target_time="12:00", verified_by=2, is_active=False)
    db.add(sch)
    db.commit()
    schedule_id = sch.id
    db.close()
    monkeypatch.setattr(scheduler, "datetime", frozen_clock(NOW))
    with patch("app.api.websocket.broadcast_sync") as broadcast:
        scheduler.check_and_trigger_scheduled_ai_calls()
    assert all(call.args[1]["schedule_id"] != schedule_id for call in broadcast.call_args_list)
