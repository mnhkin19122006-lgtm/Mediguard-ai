import asyncio
import subprocess
import uuid
from datetime import timedelta
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from main import app
from app.config import STORAGE_DIR
from app.database import SessionLocal
from app.core.security import create_access_token, get_password_hash
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.models.medication import Medication
from app.models.device_event import DeviceEvent
from app.models.interaction_log import InteractionLog
from app.api.websocket import ConnectionManager
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.delivery import ReminderDelivery, DeliveryStatus
from datetime import datetime

client = TestClient(app)


def test_reminder_replays_on_reconnect_and_only_owner_can_ack(family):
    with SessionLocal() as db:
        occurrence = MedicationOccurrence(
            schedule_id=family["elder"]["schedule_id"], elder_id=family["elder"]["id"],
            scheduled_at_utc=datetime.utcnow(), status=OccurrenceStatus.TRIGGERED,
            triggered_at=datetime.utcnow(),
        )
        db.add(occurrence)
        db.flush()
        delivery = ReminderDelivery(occurrence_id=occurrence.id, status=DeliveryStatus.PENDING)
        db.add(delivery)
        db.commit()
        delivery_id = delivery.id

    with client.websocket_connect("/api/ws/updates", subprotocols=["mediguard", f"bearer.{family['other']['token']}"]) as ws:
        ws.receive_json()
        ws.send_json({"type": "delivery_ack", "delivery_id": delivery_id})
    with SessionLocal() as db:
        assert db.get(ReminderDelivery, delivery_id).status == DeliveryStatus.PENDING

    with client.websocket_connect("/api/ws/updates", subprotocols=["mediguard", f"bearer.{family['elder']['token']}"]) as ws:
        assert ws.receive_json()["type"] == "connection_established"
        replay = ws.receive_json()
        assert replay["type"] == "incoming_call"
        assert replay["data"]["delivery_id"] == delivery_id
        ws.send_json({"type": "delivery_ack", "delivery_id": delivery_id})
        ws.send_json({"type": "ping", "client_time": 1})
        assert ws.receive_json()["type"] == "pong"
    with SessionLocal() as db:
        saved = db.get(ReminderDelivery, delivery_id)
        assert saved.status == DeliveryStatus.DELIVERED
        assert saved.delivered_at is not None


@pytest.fixture(scope="module")
def family():
    with SessionLocal() as db:
        users = []
        for role in (Role.ELDER, Role.ELDER, Role.CAREGIVER, Role.ADMIN):
            user = User(username="review_" + uuid.uuid4().hex, full_name="Review Test",
                        hashed_password=get_password_hash("review-password"), role=role)
            db.add(user)
            users.append(user)
        db.flush()
        users[2].assigned_elders.append(users[0])
        db.commit()
        result = {}
        for key, user in zip(("elder", "other", "caregiver", "admin"), users):
            result[key] = {"id": user.id, "token": create_access_token({"user_id": user.id})}
            result[key]["headers"] = {"Authorization": "Bearer " + result[key]["token"]}
        for key, user in zip(("elder", "other"), users[:2]):
            schedule = Schedule(elder_id=user.id, time_period="Sáng", target_time="08:00", verified_by=users[2].id)
            med = Medication(elder_id=user.id, name="Review Amlodipine", dosage="1", instruction="Review", time_period="Sáng")
            db.add_all([schedule, med])
            db.commit()
            result[key].update(schedule_id=schedule.id, medication_id=med.id)
        return result


@pytest.fixture
def png():
    return cv2.imencode(".png", np.full((64, 64, 3), 255, dtype=np.uint8))[1].tobytes()


def test_public_registration_cannot_create_admin():
    name = "reject_admin_" + uuid.uuid4().hex
    response = client.post("/api/auth/register", json={"username": name, "password": "test", "full_name": "Test", "role": " admin "})
    assert response.status_code == 403
    with SessionLocal() as db:
        assert db.query(User).filter_by(username=name).first() is None


def test_directory_requires_auth_and_filters_family(family):
    for endpoint in ("/api/auth/users", "/api/auth/elders"):
        assert client.get(endpoint).status_code == 401
    response = client.get("/api/auth/elders", headers=family["caregiver"]["headers"])
    assert {u["id"] for u in response.json()} == {family["elder"]["id"]}
    response = client.get("/api/auth/elders", headers=family["other"]["headers"])
    assert {u["id"] for u in response.json()} == {family["other"]["id"]}
    response = client.get("/api/auth/users", headers=family["caregiver"]["headers"])
    assert {u["id"] for u in response.json()} == {family["caregiver"]["id"]}


def test_device_authentication_and_binding(family):
    device_id = "review_" + uuid.uuid4().hex
    payload = {"device_id": device_id, "elder_id": family["elder"]["id"], "event_name": "COMPARTMENT_OPENED"}
    with SessionLocal() as db:
        old_events, old_logs = db.query(DeviceEvent).count(), db.query(InteractionLog).count()
    assert client.post("/api/devices/event", json=payload).status_code == 401
    registration = {"device_id": device_id, "elder_id": family["other"]["id"]}
    assert client.post("/api/devices/register", json=registration, headers=family["caregiver"]["headers"]).status_code == 403
    registration["elder_id"] = family["elder"]["id"]
    response = client.post("/api/devices/register", json=registration, headers=family["caregiver"]["headers"])
    assert response.status_code == 200
    headers = {"X-Device-Token": response.json()["device_token"]}
    assert client.post("/api/devices/event", json={**payload, "elder_id": family["other"]["id"]}, headers=headers).status_code == 403
    assert client.post("/api/devices/event", json={**payload, "schedule_id": family["other"]["schedule_id"]}, headers=headers).status_code == 403
    assert client.post("/api/devices/event", json=payload, headers={"X-Device-Token": "wrong"}).status_code == 401
    with SessionLocal() as db:
        assert (db.query(DeviceEvent).count(), db.query(InteractionLog).count()) == (old_events, old_logs)
    assert client.post("/api/devices/event", json=payload, headers=headers).status_code == 200


def test_prescription_owner_and_no_fabricated_diagnosis(family, png):
    response = client.post("/api/drugs/scan-prescription", headers=family["elder"]["headers"],
                           data={"text_content": "Amlodipine 5mg", "elder_id": family["elder"]["id"]},
                           files={"file": ("prescription.png", png, "image/png")})
    assert response.status_code == 200
    result = response.json()
    assert result["diagnosis"] is None and result["hospital_or_clinic"] is None
    assert result["requires_review"] is True
    url = result["prescription_image_url"]
    assert client.get(url).status_code == 401
    assert client.get(url, headers=family["other"]["headers"]).status_code == 403
    assert client.get(url, headers=family["elder"]["headers"]).status_code == 200
    assert client.get(url, headers=family["caregiver"]["headers"]).status_code == 200


def test_unknown_file_denied(family):
    path = STORAGE_DIR / "uploaded_checks" / (uuid.uuid4().hex + ".png")
    path.write_bytes(b"test")
    try:
        assert client.get("/storage/uploaded_checks/" + path.name, headers=family["elder"]["headers"]).status_code == 403
    finally:
        path.unlink()


def test_media_session_protects_audio_without_url_token(family):
    filename = uuid.uuid4().hex + ".mp3"
    path = STORAGE_DIR / "audio_cache" / filename
    path.write_bytes(b"example audio bytes")
    url = "/storage/audio_cache/" + filename
    try:
        assert client.get(url).status_code == 401
        assert client.get(url + "?token=" + family["elder"]["token"]).status_code == 401
        login = client.post("/api/auth/media-session", headers=family["elder"]["headers"])
        assert login.status_code == 200
        assert "httponly" in login.headers["set-cookie"].lower()
        cookie = login.cookies.get("mediguard_media_session")
        assert cookie
        assert client.get(url, cookies={"mediguard_media_session": cookie}).content == b"example audio bytes"
        assert client.post("/api/auth/logout", cookies={"mediguard_media_session": cookie}).status_code == 200
    finally:
        path.unlink()


def test_image_only_scan_invokes_ocr(family, png, monkeypatch):
    reader = Mock(return_value="Amlodipine 5mg")
    monkeypatch.setattr("app.api.drugs.extract_prescription_text", reader)
    response = client.post("/api/drugs/scan-prescription", headers=family["elder"]["headers"],
                           files={"file": ("prescription.png", png, "image/png")})
    assert response.status_code == 200
    assert response.json()["input_source"] == "ocr"
    reader.assert_called_once()


def test_prescription_missing_fields_are_not_invented(family):
    response = client.post("/api/drugs/scan-prescription", headers=family["elder"]["headers"], data={"text_content": "Amlodipine 5mg"})
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["dosage"] == item["time_period"] == item["instruction"] == ""
    payload = {"elder_id": family["elder"]["id"], "items": [item], "review_confirmed": True}
    assert client.post("/api/drugs/batch-add-prescription", headers=family["caregiver"]["headers"], json=payload).status_code == 400
    item.update(dosage="1 viên", time_period="Sáng", instruction="Theo đơn gốc")
    payload["review_confirmed"] = False
    assert client.post("/api/drugs/batch-add-prescription", headers=family["caregiver"]["headers"], json=payload).status_code == 400
    payload["review_confirmed"] = True
    assert client.post("/api/drugs/batch-add-prescription", headers=family["caregiver"]["headers"], json=payload).status_code == 200


def test_ocr_failure_is_explicit_and_does_not_save_file(family, png, monkeypatch):
    before = set((STORAGE_DIR / "captured_images").iterdir())
    monkeypatch.setattr("app.api.drugs.extract_prescription_text", Mock(side_effect=HTTPException(503, "OCR unavailable")))
    response = client.post("/api/drugs/scan-prescription", headers=family["elder"]["headers"],
                           files={"file": ("prescription.png", png, "image/png")})
    assert response.status_code == 503
    assert set((STORAGE_DIR / "captured_images").iterdir()) == before


def test_ocr_timeout_and_language_arguments(monkeypatch, png):
    from app.core.prescription_ocr import extract_prescription_text
    monkeypatch.setenv("TESSERACT_CMD", "tesseract-test")
    monkeypatch.setenv("OCR_LANGUAGES", "vie+eng")
    runner = Mock(return_value=subprocess.CompletedProcess([], 0, b"Amlodipine 5mg", b""))
    monkeypatch.setattr("app.core.prescription_ocr.subprocess.run", runner)
    assert extract_prescription_text(png) == "Amlodipine 5mg"
    assert runner.call_args.args[0][:7] == ["tesseract-test", "stdin", "stdout", "-l", "vie+eng", "--psm", "6"]
    runner.side_effect = subprocess.TimeoutExpired("tesseract", 30)
    with pytest.raises(HTTPException) as exc:
        extract_prescription_text(png)
    assert exc.value.status_code == 504


def test_vision_auth_and_cross_elder_schedule(family, png):
    payload = {"medication_id": family["elder"]["medication_id"], "schedule_id": family["elder"]["schedule_id"]}
    files = {"file": ("pill.png", png, "image/png")}
    assert client.post("/api/vision/verify", data=payload, files=files).status_code == 401
    assert client.post("/api/vision/verify", data=payload, files=files, headers=family["other"]["headers"]).status_code == 403
    payload["schedule_id"] = family["other"]["schedule_id"]
    assert client.post("/api/vision/verify", data=payload, files=files, headers=family["elder"]["headers"]).status_code == 403
    assert client.post("/api/vision/verify-compartment", data={"schedule_id": family["elder"]["schedule_id"]}, files=files).status_code == 401


def test_websocket_rejects_anonymous_expired_and_accepts_valid(family):
    expired = create_access_token({"user_id": family["elder"]["id"]}, expires_delta=timedelta(seconds=-1))
    for query in ("", "?token=invalid", "?token=" + expired):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/ws/updates" + query):
                pass
    with client.websocket_connect("/api/ws/updates?token=" + family["elder"]["token"]) as ws:
        assert ws.receive_json()["type"] == "connection_established"
        ws.send_json({"type": "ping", "client_time": 1})
        assert ws.receive_json()["type"] == "pong"
    with client.websocket_connect("/api/ws/updates", subprotocols=["mediguard", "bearer." + family["elder"]["token"]]) as ws:
        assert ws.accepted_subprotocol == "mediguard"
        assert ws.receive_json()["type"] == "connection_established"


def test_websocket_broadcast_filters_and_rechecks_revoked_links(family):
    class Receiver:
        def __init__(self): self.messages = []
        async def send_json(self, message): self.messages.append(message)
        async def close(self, code): pass

    manager = ConnectionManager()
    caregiver, unrelated = Receiver(), Receiver()
    manager.active_connections = {caregiver: family["caregiver"]["token"], unrelated: family["other"]["token"]}
    message = {"type": "symptom_alert", "data": {"symptom": {"elder_id": family["elder"]["id"]}}}
    asyncio.run(manager.broadcast(message))
    assert caregiver.messages == [message] and unrelated.messages == []
    with SessionLocal() as db:
        user = db.get(User, family["caregiver"]["id"])
        elder = db.get(User, family["elder"]["id"])
        user.assigned_elders.remove(elder)
        db.commit()
    try:
        asyncio.run(manager.broadcast(message))
        assert caregiver.messages == [message]
    finally:
        with SessionLocal() as db:
            caregiver = db.get(User, family["caregiver"]["id"])
            caregiver.assigned_elders.append(db.get(User, family["elder"]["id"]))
            db.commit()


def test_cors_rejects_unknown_origin():
    response = client.options("/api/auth/users", headers={"Origin": "https://untrusted.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in response.headers


def test_clinical_demo_is_gated_and_marked(family, monkeypatch):
    monkeypatch.setenv("ENABLE_CLINICAL_DEMO", "false")
    assert client.get("/api/v1/patients").status_code == 401
    assert client.get("/api/v1/patients", headers=family["caregiver"]["headers"]).status_code == 403
    assert client.get("/api/v1/patients", headers=family["admin"]["headers"]).status_code == 503
    monkeypatch.setenv("ENABLE_CLINICAL_DEMO", "true")
    response = client.get("/api/v1/patients", headers=family["admin"]["headers"])
    assert response.status_code == 200 and response.headers["X-Data-Mode"] == "demo"
    monkeypatch.setenv("ENV", "prod")
    assert client.get("/api/v1/patients", headers=family["admin"]["headers"]).status_code == 503
