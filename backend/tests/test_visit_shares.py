from datetime import timedelta
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.api.visit_shares import utcnow
from app.database import SessionLocal
from app.models.visit_share import VisitShare
from app.models.user import Role, User
from main import app
from tests.auth_helpers import ELDER_HEADERS, UNLINKED_CAREGIVER_HEADERS, auth_headers


def test_visit_share_lifecycle_and_access():
    client = TestClient(app)
    payload = {
        "elder_id": 1, "reason": "Đau đầu và chóng mặt",
        "symptom_details": "Bắt đầu sáng nay", "allergies": "Chưa rõ",
    }
    assert client.post("/api/visit-shares/", json=payload).status_code == 401
    assert client.post("/api/visit-shares/", json=payload, headers=UNLINKED_CAREGIVER_HEADERS).status_code == 403
    assert client.post("/api/visit-shares/", json={**payload, "reason": "   "}, headers=ELDER_HEADERS).status_code == 422

    created = client.post("/api/visit-shares/", json=payload, headers=ELDER_HEADERS)
    assert created.status_code == 200
    share = created.json()
    token = share["token"]
    public = client.get(f"/api/visit-shares/public/{token}")
    assert public.status_code == 200
    assert public.json()["reason"] == payload["reason"]
    assert public.json()["patient_name"]
    assert public.headers["cache-control"] == "no-store"
    assert client.get("/api/visit-shares/?elder_id=1", headers=UNLINKED_CAREGIVER_HEADERS).status_code == 403

    qr_url = f"https://app.example.com/?visit={token}"
    qr = client.post(f"/api/visit-shares/{token}/qr", json={"url": qr_url}, headers=ELDER_HEADERS)
    assert qr.status_code == 200
    assert qr.headers["content-type"].startswith("image/svg+xml")
    assert client.post(f"/api/visit-shares/{token}/qr", json={"url": "http://example.com/?visit=" + token}, headers=ELDER_HEADERS).status_code == 400
    assert client.delete(f"/api/visit-shares/{share['id']}", headers=UNLINKED_CAREGIVER_HEADERS).status_code == 403
    assert client.delete(f"/api/visit-shares/{share['id']}", headers=ELDER_HEADERS).status_code == 204
    assert client.get(f"/api/visit-shares/public/{token}").status_code == 404


def test_visit_share_expiry():
    client = TestClient(app)
    created = client.post("/api/visit-shares/", json={"elder_id": 1, "reason": "Tái khám"}, headers=ELDER_HEADERS).json()
    db = SessionLocal()
    try:
        share = db.query(VisitShare).filter(VisitShare.id == created["id"]).one()
        share.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()
    assert client.get(f"/api/visit-shares/public/{created['token']}").status_code == 404


def test_new_qr_transport_keeps_token_out_of_request_urls():
    client = TestClient(app)
    created = client.post("/api/visit-shares/", json={"elder_id": 1, "reason": "Khám định kỳ"},
                          headers=ELDER_HEADERS).json()
    token = created["token"]
    read = client.post("/api/visit-shares/public", json={"token": token})
    assert read.status_code == 200
    assert read.json()["reason"] == "Khám định kỳ"
    assert token not in str(read.request.url)
    assert read.headers["cache-control"] == "no-store"
    link = f"https://app.example.com/#visit={token}"
    qr = client.post("/api/visit-shares/qr", json={"token": token, "url": link},
                     headers=ELDER_HEADERS)
    assert qr.status_code == 200
    assert qr.headers["content-type"].startswith("image/svg+xml")
    assert token not in str(qr.request.url)
    assert client.post("/api/visit-shares/qr", json={"token": token, "url": link},
                       headers=UNLINKED_CAREGIVER_HEADERS).status_code == 403
    assert client.delete(f"/api/visit-shares/{created['id']}", headers=ELDER_HEADERS).status_code == 204
    assert client.post("/api/visit-shares/public", json={"token": token}).status_code == 404


def test_new_qr_transport_rejects_malformed_token_and_link():
    client = TestClient(app)
    assert client.post("/api/visit-shares/public", json={"token": "short"}).status_code == 422
    created = client.post("/api/visit-shares/", json={"elder_id": 1, "reason": "Khám định kỳ"},
                          headers=ELDER_HEADERS).json()
    token = created["token"]
    bad_link = f"https://app.example.com/#visit={token}&extra=1"
    assert client.post("/api/visit-shares/qr", json={"token": token, "url": bad_link},
                       headers=ELDER_HEADERS).status_code == 400


def test_admin_cannot_create_patient_share_for_non_patient_account():
    with SessionLocal() as db:
        admin = User(username="visit_admin_" + uuid4().hex, full_name="Admin",
                     hashed_password="unused", role=Role.ADMIN)
        db.add(admin)
        db.commit()
        admin_id, admin_username = admin.id, admin.username
    try:
        headers = auth_headers(admin_id, admin_username, Role.ADMIN)
        response = TestClient(app).post("/api/visit-shares/", json={
            "elder_id": admin_id, "reason": "Should not be a patient chart"
        }, headers=headers)
        assert response.status_code == 404
        with SessionLocal() as db:
            assert db.query(VisitShare).filter_by(elder_id=admin_id).count() == 0
    finally:
        with SessionLocal() as db:
            db.query(User).filter_by(id=admin_id).delete()
            db.commit()


@pytest.mark.parametrize("precreate_schema", [False, True], ids=["fresh-database", "app-created-schema"])
def test_visit_share_migration_uses_configured_database(tmp_path, precreate_schema):
    db_path = tmp_path / "migration.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    env = {**os.environ, "DATABASE_URL": database_url}
    backend_dir = Path(__file__).resolve().parents[1]
    script = """
from alembic import command
from alembic.config import Config
if __import__('os').environ['PRECREATE_SCHEMA'] == '1':
    from app.database import Base, engine
    import app.models
    Base.metadata.create_all(engine)
command.upgrade(Config('alembic.ini'), 'head')
from app.database import engine
engine.dispose()
"""
    env["PRECREATE_SCHEMA"] = "1" if precreate_schema else "0"
    result = subprocess.run([sys.executable, "-c", script], cwd=backend_dir, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    engine = create_engine(database_url)
    try:
        assert "visit_shares" in inspect(engine).get_table_names()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "f12_missed_dose_schema_repair"
    finally:
        engine.dispose()


def test_visit_share_offline_migration_generates_sql_without_opening_database(tmp_path):
    db_path = tmp_path / "offline.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path.as_posix()}", "PYTHONIOENCODING": "utf-8"}
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "d1e5a902", "--sql"],
                            cwd=backend_dir, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE visit_shares" in result.stdout
    assert "ix_visit_shares_token_hash" in result.stdout
    assert not db_path.exists()
