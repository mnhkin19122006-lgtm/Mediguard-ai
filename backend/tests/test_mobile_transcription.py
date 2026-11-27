from fastapi.testclient import TestClient

from main import app
from app.api import voice
from app.core.security import get_current_user


def test_mobile_transcription_requires_login():
    client = TestClient(app)
    response = client.post(
        "/api/voice/transcribe",
        files={"audio": ("speech.webm", b"audio", "audio/webm")},
    )
    assert response.status_code == 401


def test_mobile_transcription_uses_provider_without_saving_audio(monkeypatch):
    class ProviderResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"text": "Xin chào bác"}

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, **kwargs):
            assert url.endswith("/audio/transcriptions")
            assert kwargs["data"]["language"] == "vi"
            assert kwargs["files"]["file"][1] == b"audio"
            return ProviderResponse()

    monkeypatch.setattr(voice, "get_groq_key", lambda: "test-key")
    monkeypatch.setattr(voice.httpx, "AsyncClient", FakeClient)
    app.dependency_overrides[get_current_user] = lambda: object()
    try:
        client = TestClient(app)
        response = client.post(
            "/api/voice/transcribe",
            files={"audio": ("speech.webm", b"audio", "audio/webm")},
        )
        assert response.status_code == 200
        assert response.json() == {"text": "Xin chào bác"}
    finally:
        app.dependency_overrides.clear()
