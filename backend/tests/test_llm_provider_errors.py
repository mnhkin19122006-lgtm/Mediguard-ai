import asyncio
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.llm_service import get_smart_llm_reply, query_openai_llm
from main import app
from tests.auth_helpers import ELDER_HEADERS


class ExhaustedCredits(Exception):
    status_code = 429
    code = "credit_balance_exhausted"


def test_openai_credit_exhaustion_is_reported_without_sdk_retries():
    with patch("openai.OpenAI") as client_class:
        client_class.return_value.chat.completions.create.side_effect = ExhaustedCredits()
        result = asyncio.run(query_openai_llm("Xin chào", "Trả lời ngắn", "sk-valid-example-key-12345", return_metadata=True))

    assert result == {"text": None, "error_type": "quota_exhausted"}
    assert client_class.call_args.kwargs["max_retries"] == 0


def test_fallback_reports_last_provider_failure():
    groq_failure = {"text": None, "error_type": "quota_exhausted"}
    with patch("app.core.llm_service.get_groq_key", return_value="gsk_valid-example-key-12345"), \
         patch("app.core.llm_service.query_groq_llm", return_value=groq_failure):
        result = asyncio.run(get_smart_llm_reply("Kể cho bác nghe chuyện vui", return_metadata=True))

    assert result["model"] == "contextual_fallback"
    assert result["error_type"] == "quota_exhausted"
    assert result["text"]


def test_voice_chat_endpoint_returns_spoken_fallback_and_api_reason():
    fallback = {
        "text": "Dạ thưa Bác, cháu vẫn ở đây để trò chuyện cùng Bác ạ.",
        "model": "contextual_fallback",
        "error_type": "quota_exhausted",
        "grounding_used": False,
        "sources": [],
    }
    with patch("app.api.ai.get_smart_llm_reply", new_callable=AsyncMock, return_value=fallback), \
         patch("app.api.ai.resolve_audio_file", new_callable=AsyncMock, return_value=None):
        response = TestClient(app, headers=ELDER_HEADERS).post(
            "/api/ai/fast-reply",
            json={"elder_id": 1, "message": "Kể cho bác một chuyện vui bất ngờ đi cháu"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == fallback["text"]
    assert body["intent"] == "COMPANION_CHAT"
    assert body["llm_error_type"] == "quota_exhausted"
    assert body["audio_url"] is None
