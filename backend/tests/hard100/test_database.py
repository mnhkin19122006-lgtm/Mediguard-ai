import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import DatabaseError, OperationalError

from app.database import Base, SessionLocal, engine, check_database_health
from app.models.interaction_log import InteractionLog
from app.models.schedule import Schedule
from tests.hard100.test_scheduler import ack_between_alert_check_and_commit, alert_count


def test_F02_ack_alert_transaction_interleaving_is_consistent(monkeypatch, caplog):
    schedule_id, ack_count, insertions = ack_between_alert_check_and_commit(monkeypatch)
    assert ack_count == insertions == 1
    assert "Lỗi trong check_unresponsive_elders" not in caplog.text
    assert alert_count(schedule_id) == 0


def test_F06_schedule_and_ack_survive_database_reopen():
    db = SessionLocal()
    schedule = Schedule(elder_id=1, time_period="Persist" + uuid4().hex[:8], target_time="07:30", verified_by=2)
    db.add(schedule)
    db.flush()
    db.add(InteractionLog(schedule_id=schedule.id, elder_id=1, event_type="user_responded"))
    db.commit()
    schedule_id = schedule.id
    db.close()

    engine.dispose()
    reopened = SessionLocal()
    try:
        persisted = reopened.get(Schedule, schedule_id)
        assert persisted is not None
        assert persisted.target_time == "07:30"
        assert reopened.query(InteractionLog).filter_by(schedule_id=schedule_id, event_type="user_responded").count() == 1
    finally:
        reopened.close()


def test_F09_corrupted_database_is_not_silently_replaced(tmp_path):
    db_path = tmp_path / "corrupt.db"
    marker = b"synthetic-corrupt-sqlite-file"
    db_path.write_bytes(marker)
    isolated_engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    try:
        with pytest.raises(DatabaseError):
            Base.metadata.create_all(isolated_engine)
        assert db_path.read_bytes() == marker
    finally:
        isolated_engine.dispose()


def test_F09_check_database_health_returns_false_on_corrupted_db(tmp_path):
    """
    F09: check_database_health phải trả False khi CSDL bị hỏng (không được
    giả định CSDL luôn khả dụng).
    """
    db_path = tmp_path / "corrupt_health.db"
    marker = b"synthetic-corrupt-sqlite-file"
    db_path.write_bytes(marker)
    isolated_engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    try:
        assert check_database_health(bind_engine=isolated_engine) is False
    finally:
        isolated_engine.dispose()


def test_F09_check_database_health_returns_true_on_valid_db():
    """check_database_health phải trả True khi CSDL bình thường."""
    assert check_database_health() is True
