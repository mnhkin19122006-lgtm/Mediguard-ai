from datetime import datetime, timedelta
import base64
import json
import asyncio
import logging
import os
import subprocess
import sys
from unittest.mock import patch

import httpx

from fastapi.testclient import TestClient
from jose import jwt

from app.config import ALGORITHM, SECRET_KEY
from app.core import security
from app.core import notifier
from main import app
from tests.auth_helpers import ELDER_HEADERS


client = TestClient(app)


def test_G01_tampered_jwt_is_rejected():
    token = ELDER_HEADERS["Authorization"].split()[1]
    parts = token.split(".")
    payload = parts[1]
    position = len(payload) // 2
    parts[1] = payload[:position] + ("A" if payload[position] != "A" else "B") + payload[position + 1:]
    result = client.get("/api/schedules/", headers={"Authorization": "Bearer " + ".".join(parts)})
    assert result.status_code == 401


def test_G02_none_and_wrong_algorithm_are_rejected():
    def segment(value):
        return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).decode().rstrip("=")

    unsigned = segment({"alg": "none", "typ": "JWT"}) + "." + segment({"user_id": 1, "sub": "ong_ba"}) + "."
    wrong = jwt.encode({"user_id": 1, "sub": "ong_ba"}, key=SECRET_KEY, algorithm="HS384")
    for token in (unsigned, wrong):
        assert client.get("/api/schedules/", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_G03_expired_jwt_is_rejected():
    expired = jwt.encode({"user_id": 1, "sub": "ong_ba", "exp": datetime.utcnow() - timedelta(seconds=1)}, SECRET_KEY, algorithm=ALGORITHM)
    assert client.get("/api/schedules/", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_G04_elder_cannot_read_other_elder_schedule():
    result = client.get("/api/schedules/?elder_id=999999", headers=ELDER_HEADERS)
    assert result.status_code == 403


def test_G05_sequential_id_enumeration_is_denied():
    for elder_id in range(2, 12):
        schedules = client.get(f"/api/schedules/?elder_id={elder_id}", headers=ELDER_HEADERS)
        logs = client.get(f"/api/logs/?elder_id={elder_id}", headers=ELDER_HEADERS)
        assert schedules.status_code == logs.status_code == 403


def test_G06_pin_bruteforce_is_rate_limited():
    responses = [client.post("/api/auth/verify-pin", json={"pin": f"{number:04d}"}, headers=ELDER_HEADERS) for number in range(20)]
    assert any(response.status_code == 429 for response in responses), "No PIN attempt throttling detected"


def test_G07_default_pin_is_not_accepted(monkeypatch):
    monkeypatch.setattr(security, "CAREGIVER_PIN", "1234")
    assert security.verify_kiosk_pin("1234") is False, "Default PIN permits kiosk settings access"


def test_G08_foreign_cors_origin_cannot_use_credentials():
    response = client.options(
        "/api/schedules/",
        headers={"Origin": "https://foreign.invalid", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 400
    assert response.headers.get("access-control-allow-origin") != "https://foreign.invalid"


def test_G09_weak_secret_prevents_startup(tmp_path):
    env = os.environ.copy()
    env["SECRET_KEY"] = "weak-synthetic-key"
    env["MEDIGUARD_STORAGE_DIR"] = str(tmp_path / "storage")
    proc = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=__import__("pathlib").Path(__file__).resolve().parents[2],
        env=env, capture_output=True, text=True, timeout=15,
    )
    assert proc.returncode != 0
    assert "weak-synthetic-key" not in proc.stdout + proc.stderr
    assert "SECRET_KEY" in proc.stderr


def test_G10_telegram_request_log_does_not_expose_bot_token(monkeypatch, caplog):
    token = "synthetic-bot-token-for-log-audit"
    original_client = httpx.AsyncClient
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setattr(
        notifier.httpx, "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True})), **kwargs
        ),
    )
    with caplog.at_level(logging.INFO):
        assert asyncio.run(notifier.send_telegram_alert("Synthetic alert")) is True
    assert token not in caplog.text
