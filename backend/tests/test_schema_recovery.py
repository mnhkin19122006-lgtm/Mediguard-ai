"""Schema readiness and additive repair of a populated f11 SQLite database."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from datetime import datetime
from unittest.mock import patch

from fastapi.testclient import TestClient

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import Base, schema_readiness
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.interaction_log import InteractionLog


def _legacy_database(path):
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    elder = User(username="synthetic_elder", full_name="Synthetic Elder",
                 hashed_password="test-only", role=Role.ELDER)
    caregiver = User(username="synthetic_caregiver", full_name="Synthetic Caregiver",
                     hashed_password="test-only", role=Role.CAREGIVER)
    db.add_all((elder, caregiver))
    db.flush()
    schedule = Schedule(elder_id=elder.id, verified_by=caregiver.id,
                        time_period="Morning", target_time="08:00")
    db.add(schedule)
    db.flush()
    occurrence = MedicationOccurrence(schedule_id=schedule.id, elder_id=elder.id,
                                      scheduled_at_utc=datetime(2030, 1, 2, 8),
                                      triggered_at=datetime(2030, 1, 2, 8),
                                      status=OccurrenceStatus.TRIGGERED,
                                      timezone_verified=True)
    db.add(occurrence)
    reminder = InteractionLog(schedule_id=schedule.id, elder_id=elder.id,
                              event_type="reminder_sent")
    alert = InteractionLog(schedule_id=schedule.id, elder_id=elder.id,
                           event_type="alert")
    db.add_all((reminder, alert))
    db.commit()
    ids = (elder.id, occurrence.id, reminder.id, alert.id)
    db.close()
    engine.dispose()
    connection = sqlite3.connect(path)
    connection.execute("DROP TABLE missed_dose_delivery_attempts")
    connection.execute("DROP TABLE missed_dose_deliveries")
    connection.execute("ALTER TABLE users DROP COLUMN timezone")
    connection.execute("CREATE TABLE missed_dose_deliveries (id INTEGER PRIMARY KEY, alert_log_id INTEGER NOT NULL UNIQUE REFERENCES interaction_logs(id), occurrence_id INTEGER UNIQUE REFERENCES medication_occurrences(id), reminder_log_id INTEGER UNIQUE REFERENCES interaction_logs(id), elder_id INTEGER NOT NULL REFERENCES users(id), status VARCHAR(32) NOT NULL, attempts INTEGER NOT NULL, max_attempts INTEGER NOT NULL, next_attempt_at DATETIME, lease_until DATETIME, failure_code VARCHAR(64), accepted_at DATETIME, acknowledged_at DATETIME, created_at DATETIME NOT NULL)")
    connection.execute("CREATE TABLE missed_dose_delivery_attempts (id INTEGER PRIMARY KEY, delivery_id INTEGER NOT NULL REFERENCES missed_dose_deliveries(id), attempt_number INTEGER NOT NULL, started_at DATETIME NOT NULL, finished_at DATETIME, outcome VARCHAR(32) NOT NULL, failure_code VARCHAR(64), UNIQUE(delivery_id,attempt_number))")
    connection.execute("INSERT INTO missed_dose_deliveries(id,alert_log_id,occurrence_id,reminder_log_id,elder_id,status,attempts,max_attempts,created_at) VALUES(1,?,?,?,?,'FAILED',1,3,'2030-01-02 08:30:00')",
                       (ids[3], ids[1], ids[2], ids[0]))
    connection.execute("INSERT INTO missed_dose_delivery_attempts(id,delivery_id,attempt_number,started_at,outcome,failure_code) VALUES(1,1,1,'2030-01-02 08:30:00','FAILED','SYNTHETIC')")
    connection.execute("CREATE TABLE alembic_version(version_num VARCHAR(32) NOT NULL)")
    connection.execute("INSERT INTO alembic_version VALUES('f11_missed_dose_delivery')")
    connection.commit()
    connection.close()
    return ids


def test_populated_legacy_repair_preserves_rows(tmp_path):
    path = tmp_path / "populated.db"
    ids = _legacy_database(path)
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    before = schema_readiness(bind_engine=engine)
    assert not before["ready"] and "users.timezone" in before["missing"]
    engine.dispose()


    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}",
           "SECRET_KEY": "schema-recovery-test-key-over-32-characters",
           "ENV": "dev", "SEED_DEMO_DATA": "false"}
    for _ in range(2):
        result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                                cwd=backend, env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    assert schema_readiness(bind_engine=engine)["ready"]
    with engine.connect() as connection:
        assert connection.execute(text("SELECT patient_id, occurrence_id, alert_id, legacy_reminder_log_id, status, attempts FROM missed_dose_deliveries")).one() == (ids[0], ids[1], ids[3], ids[2], "FAILED", 1)
        assert connection.execute(text("SELECT outcome, failure_code FROM missed_dose_delivery_attempts")).one() == ("FAILED", "SYNTHETIC")
        assert connection.execute(text("SELECT count(*) FROM interaction_logs")).scalar_one() == 2
        assert connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
    engine.dispose()


def test_unattributed_legacy_delivery_requires_manual_review(tmp_path):
    path = tmp_path / "orphan.db"
    _legacy_database(path)
    connection = sqlite3.connect(path)
    connection.execute("UPDATE missed_dose_deliveries SET occurrence_id=NULL")
    connection.commit()
    connection.close()
    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}",
           "SECRET_KEY": "schema-recovery-test-key-over-32-characters",
           "ENV": "dev", "SEED_DEMO_DATA": "false"}
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                            cwd=backend, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0 and "manual review" in result.stderr
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "f11_missed_dose_delivery"
    assert connection.execute("SELECT count(*) FROM missed_dose_deliveries").fetchone()[0] == 1
    connection.close()


def test_incompatible_schema_keeps_liveness_and_blocks_workers():
    from main import app
    invalid = {"ready": False, "missing": ["users.timezone", "missed_dose_deliveries.patient_id"],
               "current_revision": "f11_missed_dose_delivery",
               "expected_revision": "f12_missed_dose_schema_repair"}
    try:
        with patch("main.schema_readiness", return_value=invalid), \
             patch("main.start_scheduler") as scheduler, \
             patch("main.seed_sample_data") as seed:
            with TestClient(app) as client:
                assert client.get("/api/ping").status_code == 200
                assert client.get("/api/ready").status_code == 503
                assert client.post("/api/auth/login", json={"username": "synthetic", "password": "wrong"}).status_code == 503
                scheduler.assert_not_called()
                seed.assert_not_called()
    finally:
        app.state.schema_ready = True
        app.state.medication_ready = True


def test_unconfigured_patient_timezone_blocks_scheduler_but_keeps_login_available():
    from main import app
    valid = {"ready": True, "missing": [],
             "current_revision": "f12_missed_dose_schema_repair",
             "expected_revision": "f12_missed_dose_schema_repair"}
    try:
        with patch("main.schema_readiness", return_value=valid), \
             patch("main.seed_sample_data", return_value=True), \
             patch("main._medication_timezones_configured", return_value=False), \
             patch("main.start_scheduler") as scheduler:
            with TestClient(app) as client:
                assert client.get("/api/ping").status_code == 200
                assert client.get("/api/ready").status_code == 503
                assert "patient_timezone_unconfigured" in client.get("/api/ready").json()["missing"]
                assert client.get("/api/ready").json()["database"] == "ready"
                assert client.post("/api/auth/login", json={"username": "missing", "password": "wrong"}).status_code == 401
                scheduler.assert_not_called()
    finally:
        app.state.schema_ready = True
        app.state.medication_ready = True
