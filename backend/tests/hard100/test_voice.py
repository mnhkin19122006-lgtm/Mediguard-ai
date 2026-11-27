import asyncio
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.voice import tts_service as tts
from app.api import ai as ai_api
from app.database import SessionLocal
from app.models.interaction_log import InteractionLog
from fastapi.testclient import TestClient
from main import app
from tests.auth_helpers import ELDER_HEADERS


def test_H01_hoaimy_voice_is_passed_to_edge_tts():
    text = "Xin chào Hoài My " + uuid4().hex[:8]
    with patch.object(tts.edge_tts, "Communicate") as communicate, \
         patch.object(tts, "fetch_google_tts", new_callable=AsyncMock) as google:
        async def save(path):
            __import__("pathlib").Path(path).write_bytes(b"ID3" + b"x" * (tts.MIN_VALID_SIZE + 1))
        communicate.return_value.save.side_effect = save
        filename = asyncio.run(tts.text_to_speech(text, voice="vi-VN-HoaiMyNeural", rate="+0%"))
    assert filename.endswith(".mp3")
    assert communicate.call_args.kwargs["voice"] == "vi-VN-HoaiMyNeural"
    google.assert_not_awaited()


def test_H02_invalid_rate_is_normalized():
    voice, rate, volume = tts.sanitize_tts_params("vi-VN-HoaiMyNeural", "+fast%", "bad")
    assert voice == "vi-VN-HoaiMyNeural"
    assert rate == "+0%"
    assert volume == "+0%"


def test_H03_edge_network_failure_uses_offline_safe_result():
    text = "TTS unavailable " + uuid4().hex[:8]
    with patch.object(tts.edge_tts, "Communicate", side_effect=OSError("synthetic network outage")), \
         patch.object(tts, "fetch_google_tts", new_callable=AsyncMock, side_effect=OSError("synthetic network outage")):
        filename = asyncio.run(tts.text_to_speech(text, voice="vi-VN-HoaiMyNeural"))
    assert filename == ""
    assert not list(tts.AUDIO_CACHE_DIR.glob("*.tmp"))


def test_H04_slow_tts_returns_text_before_audio_deadline():
    async def never_finishes(*args, **kwargs):
        await asyncio.Event().wait()

    with patch.object(ai_api, "get_cached_tts", return_value=None), \
         patch.object(ai_api, "text_to_speech", side_effect=never_finishes):
        result = asyncio.run(ai_api.resolve_audio_file("Synthetic spoken reply"))
    assert result is None


def test_H10_replaying_cached_audio_does_not_create_reminder():
    db = SessionLocal()
    try:
        before = db.query(InteractionLog).filter_by(event_type="reminder_sent").count()
    finally:
        db.close()
    with patch("app.api.voice.get_cached_tts", return_value="synthetic_cached.mp3"):
        result = TestClient(app).post("/api/voice/speak", json={"text": "Synthetic replay"}, headers=ELDER_HEADERS)
    assert result.status_code == 200
    assert result.json()["audio_url"].endswith("synthetic_cached.mp3")
    db = SessionLocal()
    try:
        after = db.query(InteractionLog).filter_by(event_type="reminder_sent").count()
    finally:
        db.close()
    assert after == before


def test_speak_requires_login_and_bounds_text():
    client = TestClient(app)
    assert client.post("/api/voice/speak", json={"text": "Hello"}).status_code == 401
    assert client.post("/api/voice/speak", json={"text": "x" * 1001}, headers=ELDER_HEADERS).status_code == 422
