import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from main import app
from tests.auth_helpers import ELDER_HEADERS, CAREGIVER_HEADERS
from app.database import SessionLocal
from app.models.symptom_log import SymptomLog
from app.models.emergency_delivery import EmergencyDelivery, EmergencyDeliveryAttempt
from app.services import emergency_delivery as service
from app.core.zalo_service import ZaloSendError, zalo_service

client = TestClient(app)


def _report(provider_result=False, request_id=None):
    key = request_id or uuid4().hex
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=provider_result):
        response = client.post("/api/symptoms/report", headers=ELDER_HEADERS, json={
            "elder_id": 1, "symptom_name": "đau tức ngực", "request_id": key,
        })
    assert response.status_code == 200, response.text
    return response.json(), key


def _delivery(symptom_id):
    db = SessionLocal()
    try:
        rows = db.query(EmergencyDelivery).filter_by(symptom_id=symptom_id).all()
        return {row.channel: (row.id, row.status, row.attempts, row.failure_code) for row in rows}
    finally:
        db.close()


def test_provider_acceptance_is_not_caregiver_ack():
    result, _ = _report(True)
    assert result["notification_status"] == "PROVIDER_ACCEPTED"
    assert result["caregiver_notified"] is True
    assert result["symptom"]["caregiver_confirmed"] is False
    rows = _delivery(result["symptom"]["id"])
    assert rows["telegram"][1] == "PROVIDER_ACCEPTED"
    assert rows["zalo"][1:] == ("FAILED", 0, "UNSUPPORTED_ZALO_TEXT")


def test_provider_rejection_is_traceable_and_not_success():
    result, _ = _report(False)
    assert result["caregiver_notified"] is False
    assert result["notification_status"] == "FAILED"
    delivery_id = _delivery(result["symptom"]["id"])["telegram"][0]
    db = SessionLocal()
    try:
        attempt = db.query(EmergencyDeliveryAttempt).filter_by(delivery_id=delivery_id).one()
        assert attempt.outcome == "FAILED"
        assert attempt.finished_at is not None
    finally:
        db.close()


def test_timeout_remains_unknown_and_recoverable():
    result, _ = _report(False)
    delivery_id = _delivery(result["symptom"]["id"])["telegram"][0]
    db = SessionLocal()
    try:
        delivery = db.query(EmergencyDelivery).filter_by(id=delivery_id).one()
        delivery.next_attempt_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock,
                      side_effect=TimeoutError("synthetic timeout")):
        assert asyncio.run(service.deliver(delivery_id)) is False
    rows = _delivery(result["symptom"]["id"])
    assert rows["telegram"][1:3] == ("UNKNOWN", 2)
    db = SessionLocal()
    try:
        assert db.query(EmergencyDelivery).filter_by(id=delivery_id).one().next_attempt_at is not None
    finally:
        db.close()


def test_duplicate_request_has_one_logical_alert():
    key = uuid4().hex
    first, _ = _report(False, key)
    second, _ = _report(False, key)
    assert second["duplicate"] is True
    assert second["symptom"]["id"] == first["symptom"]["id"]
    assert len(_delivery(first["symptom"]["id"])) == 2


def test_concurrent_duplicate_requests_have_one_logical_alert():
    key = uuid4().hex
    payload = {"elder_id": 1, "symptom_name": "đau tức ngực", "request_id": key}
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=False):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: client.post(
                "/api/symptoms/report", headers=ELDER_HEADERS, json=payload), range(2)))
    assert all(result.status_code == 200 for result in results)
    db = SessionLocal()
    try:
        assert db.query(SymptomLog).filter_by(elder_id=1, alert_key=f"symptom:{key}").count() == 1
    finally:
        db.close()


def test_retry_limit_and_restart_recovery():
    result, _ = _report(False)
    delivery_id = _delivery(result["symptom"]["id"])["telegram"][0]
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=False) as send:
        for expected in (2, 3):
            db = SessionLocal()
            try:
                delivery = db.query(EmergencyDelivery).filter_by(id=delivery_id).one()
                delivery.next_attempt_at = datetime.utcnow() - timedelta(seconds=1)
                db.commit()
            finally:
                db.close()
            service.recover_pending()
            assert _delivery(result["symptom"]["id"])["telegram"][2] == expected
        service.recover_pending()
        assert send.await_count == 2
    db = SessionLocal()
    try:
        assert db.query(EmergencyDeliveryAttempt).filter_by(delivery_id=delivery_id).count() == 3
    finally:
        db.close()


def test_restart_recovers_pending_without_request_context():
    db = SessionLocal()
    try:
        symptom = SymptomLog(elder_id=1, symptom_name="synthetic restart", reported_date=date.today().isoformat())
        db.add(symptom)
        service.enqueue(db, symptom, "synthetic alert")
        db.commit()
        symptom_id = symptom.id
    finally:
        db.close()
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=True) as send:
        service.recover_pending()
        assert send.await_count == 1
    assert _delivery(symptom_id)["telegram"][1] == "PROVIDER_ACCEPTED"


def test_caregiver_ack_is_separate_from_provider_acceptance():
    result, _ = _report(False)
    symptom_id = result["symptom"]["id"]
    confirmed = client.post(f"/api/symptoms/{symptom_id}/confirm", headers=CAREGIVER_HEADERS, json={})
    assert confirmed.status_code == 200
    assert confirmed.json()["symptom"]["notification_status"] == "CAREGIVER_ACKNOWLEDGED"
    assert confirmed.json()["symptom"]["caregiver_notified"] is False
    db = SessionLocal()
    try:
        assert all(d.acknowledged_at is not None for d in db.query(EmergencyDelivery).filter_by(symptom_id=symptom_id))
    finally:
        db.close()


def test_unsupported_zalo_never_reports_success():
    with pytest.raises(ZaloSendError) as exc:
        asyncio.run(zalo_service.send_text_message(elder_id=1, text="synthetic"))
    assert exc.value.code == "UNSUPPORTED_ZALO_TEXT"
    assert exc.value.delivery_status == "FAILED"


def test_ai_emergency_failure_and_duplicate_are_truthful():
    request_id = uuid4().hex
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=False):
        first = client.post("/api/ai/fast-reply", headers=ELDER_HEADERS, json={
            "elder_id": 1, "message": "cứu tôi", "request_id": request_id, "need_audio": False,
        })
        second = client.post("/api/ai/fast-reply", headers=ELDER_HEADERS, json={
            "elder_id": 1, "message": "cứu tôi", "request_id": request_id, "need_audio": False,
        })
    assert first.status_code == second.status_code == 200
    assert first.json()["caregiver_notified"] is False
    assert first.json()["notification_status"] == "FAILED"
    assert second.json()["duplicate"] is True
    assert second.json()["caregiver_notified"] is False
    assert "chưa" in first.json()["reply"].lower()
    db = SessionLocal()
    try:
        assert db.query(SymptomLog).filter_by(elder_id=1, alert_key=f"ai:{request_id}").count() == 1
    finally:
        db.close()


def test_voice_emergency_failure_is_persisted():
    request_id = uuid4().hex
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=False):
        response = client.post("/api/voice/process", headers=ELDER_HEADERS, json={
            "elder_id": 1, "user_speech": "Bác khó thở", "request_id": request_id,
        })
    assert response.status_code == 200
    assert "chưa xác nhận" in response.json()["reply_speech"].lower()
    db = SessionLocal()
    try:
        symptom = db.query(SymptomLog).filter_by(elder_id=1, alert_key=f"voice:{request_id}").one()
        assert symptom.notification_status == "FAILED"
        assert symptom.caregiver_notified is False
        assert _delivery(symptom.id)["telegram"][1] == "FAILED"
    finally:
        db.close()


def test_ai_dangerous_medication_alert_is_persisted():
    request_id = uuid4().hex
    with patch.object(service, "send_telegram_alert", new_callable=AsyncMock, return_value=False):
        response = client.post("/api/ai/fast-reply", headers=ELDER_HEADERS, json={
            "elder_id": 1, "message": "Bác muốn uống bù thuốc", "request_id": request_id,
        })
    assert response.status_code == 200
    assert response.json()["intent"] == "DANGEROUS_REQUEST"
    assert response.json()["caregiver_notified"] is False
    db = SessionLocal()
    try:
        symptom = db.query(SymptomLog).filter_by(elder_id=1, alert_key=f"ai:{request_id}").one()
        assert symptom.notification_status == "FAILED"
        assert _delivery(symptom.id)["telegram"][1] == "FAILED"
    finally:
        db.close()
