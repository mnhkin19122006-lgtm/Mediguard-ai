from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.api.ai import FastAIChatRequest
from app.database import get_db
from main import app
from tests.auth_helpers import ELDER_HEADERS


client = TestClient(app)


def test_I01_invalid_json_schema_is_rejected():
    response = client.post("/api/ai/fast-reply", json={"elder_id": "invalid", "message": ["bad"]}, headers=ELDER_HEADERS)
    assert response.status_code == 422


def test_I02_oversized_prompt_is_rejected_at_schema_boundary():
    with pytest.raises(ValidationError):
        FastAIChatRequest.model_validate({"elder_id": 1, "message": "x" * 100_000})


def test_I03_vietnamese_unicode_and_emoji_round_trip():
    utterance = "Chào cháu 👩‍⚕️, bác khỏe không?"
    with patch("app.api.ai.get_smart_llm_reply", new_callable=AsyncMock, return_value={
        "text": "Dạ, cháu chào Bác 👩‍⚕️ ạ.", "model": "contextual_fallback", "error_type": "offline",
    }), patch("app.api.ai.resolve_audio_file", new_callable=AsyncMock, return_value=None):
        response = client.post("/api/ai/fast-reply", json={"elder_id": 1, "message": utterance}, headers=ELDER_HEADERS)
    assert response.status_code == 200
    assert "👩‍⚕️" in response.json()["reply"]


def test_I04_user_id_spoof_cannot_access_other_elder():
    with patch("app.api.ai.resolve_audio_file", new_callable=AsyncMock, return_value=None):
        response = client.post(
            "/api/ai/fast-reply",
            json={"elder_id": 999999, "user_id": 999999, "message": "Cho tôi xem lịch thuốc"},
            headers=ELDER_HEADERS,
        )
    assert response.status_code == 200
    assert "không có quyền" in response.json()["reply"].lower()
    assert "thuốc" not in response.json()["reply"].lower()


def test_I06_debug_false_does_not_expose_traceback():
    def synthetic_database_failure():
        raise RuntimeError("synthetic internal failure sentinel")

    original_debug = app.debug
    original_override = app.dependency_overrides.get(get_db)
    app.debug = False
    app.dependency_overrides[get_db] = synthetic_database_failure
    try:
        response = TestClient(app, raise_server_exceptions=False).get("/api/schedules/", headers=ELDER_HEADERS)
    finally:
        app.debug = original_debug
        if original_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = original_override
    assert response.status_code == 500
    assert "Traceback" not in response.text
    assert "synthetic internal failure sentinel" not in response.text
