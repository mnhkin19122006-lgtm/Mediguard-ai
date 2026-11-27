import asyncio
import logging
from unittest.mock import patch

import httpx

from app.core import notifier
from app.database import SessionLocal
from app.models.schedule import Schedule
from fastapi.testclient import TestClient
from main import app
from tests.auth_helpers import ELDER_HEADERS
from uuid import uuid4
from unittest.mock import AsyncMock


TOKEN = "synthetic-bot-token-12345"


def send_with_transport(monkeypatch, status, body, message="Synthetic alert"):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(status, json=body)

    original_client = httpx.AsyncClient
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setattr(
        notifier.httpx, "AsyncClient",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handle), **kwargs),
    )
    return asyncio.run(notifier.send_telegram_alert(message)), requests


def test_E05_missing_chat_id_never_posts(monkeypatch, caplog):
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", "")
    with patch.object(notifier.httpx, "AsyncClient") as client, caplog.at_level(logging.WARNING):
        result = asyncio.run(notifier.send_telegram_alert("Synthetic alert"))
    assert result is False
    client.assert_not_called()
    assert "TELEGRAM_CHAT_ID" in caplog.text
    assert TOKEN not in caplog.text


def test_E06_unauthorized_bot_does_not_leak_or_retry(monkeypatch, caplog):
    with caplog.at_level(logging.ERROR):
        result, requests = send_with_transport(
            monkeypatch, 401, {"ok": False, "description": f"Unauthorized {TOKEN}"}
        )
    assert result is False
    assert len(requests) == 1
    assert TOKEN not in caplog.text


def test_E07_user_html_is_escaped_before_telegram(monkeypatch):
    result, requests = send_with_transport(
        monkeypatch, 200, {"ok": True}, "Synthetic <a href='https://evil.invalid'>caregiver</a>"
    )
    assert result is True
    payload = __import__("json").loads(requests[0].content)
    assert "<a href=" not in payload["text"], "Untrusted text must not create Telegram HTML links"


def test_http_200_without_provider_ok_is_not_accepted(monkeypatch):
    result, requests = send_with_transport(monkeypatch, 200, {"ok": False})
    assert result is False
    assert len(requests) == 1


def test_E08_private_note_is_not_sent_to_telegram(monkeypatch):
    result, requests = send_with_transport(
        monkeypatch, 200, {"ok": True}, "Please check. PRIVATE_NOTE: synthetic-only"
    )
    assert result is True
    payload = __import__("json").loads(requests[0].content)
    assert "PRIVATE_NOTE" not in payload["text"]


def test_E10_telegram_timeout_does_not_block_response_ack():
    db = SessionLocal()
    sch = Schedule(elder_id=1, time_period="Uncertain" + uuid4().hex[:8], target_time="12:00", verified_by=2)
    db.add(sch)
    db.commit()
    schedule_id = sch.id
    db.close()
    with patch("app.api.schedules.generate_unsure_speech", new_callable=AsyncMock, return_value=("", "Please check")), \
         patch("app.api.schedules.send_telegram_alert", new_callable=AsyncMock, side_effect=TimeoutError("synthetic timeout")), \
         patch("app.api.schedules.broadcast_sync"):
        result = TestClient(app, headers=ELDER_HEADERS, raise_server_exceptions=False).post(
            f"/api/schedules/{schedule_id}/respond", json={"response_type": "UNSURE"}
        )
    assert result.status_code == 200
    assert result.json()["status"] == "UNSURE_REPORTED"
