import asyncio
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.core.llm_service import get_smart_llm_reply, query_groq_llm, _mask_api_key_in_string
from main import app
from tests.auth_helpers import CAREGIVER_HEADERS


def test_groq_uses_documented_endpoint_and_configured_model(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value.choices[0].message.content = "Bốn là đáp án đúng."
    with patch("openai.OpenAI", return_value=fake_client) as client_class:
        result = asyncio.run(query_groq_llm("Hai cộng hai?", "Trả lời ngắn.", "gsk_test-key-1234567890", return_metadata=True))

    assert result["text"] == "Bốn là đáp án đúng."
    assert client_class.call_args.kwargs["base_url"] == "https://api.groq.com/openai/v1"
    assert fake_client.chat.completions.create.call_args.kwargs["model"] == "openai/gpt-oss-20b"
    assert fake_client.chat.completions.create.call_args.kwargs["max_completion_tokens"] == 1024
    assert fake_client.chat.completions.create.call_args.kwargs["reasoning_effort"] == "low"


def test_groq_is_the_only_runtime_provider(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    answer = {"text": "Dạ, cháu đang ở đây để trò chuyện cùng Bác.", "error_type": None}
    with patch("app.core.llm_service.get_groq_key", return_value="gsk_test-key-1234567890"), \
         patch("app.core.llm_service.query_groq_llm", return_value=answer) as groq, \
         patch("app.core.llm_service.query_gemini_llm") as gemini, \
         patch("app.core.llm_service.query_openai_llm") as openai:
        result = asyncio.run(get_smart_llm_reply("Chào cháu", return_metadata=True))

    assert result["model"] == "openai/gpt-oss-20b"
    groq.assert_awaited_once()
    gemini.assert_not_called()
    openai.assert_not_called()


def test_live_information_without_search_falls_back():
    with patch("app.core.llm_service.get_groq_key", return_value="gsk_test-key-1234567890"), \
         patch("app.core.llm_service.query_groq_llm") as groq:
        result = asyncio.run(get_smart_llm_reply(
            "Tin tức hôm nay có gì?", use_grounding=True, return_metadata=True
        ))
    groq.assert_not_called()
    assert result["model"] == "contextual_fallback"
    assert result["grounding_used"] is False
    assert result["sources"] == []


def test_llm_config_reports_groq_without_exposing_key():
    with patch("app.api.ai.get_groq_key", return_value="gsk_private-key-1234567890"):
        response = TestClient(app).get("/api/ai/llm-config", headers=CAREGIVER_HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["has_groq"] is True
    assert body["active_provider"].startswith("Groq")
    assert "gsk_private-key-1234567890" not in response.text
    assert "gsk_private-key-1234567890" not in _mask_api_key_in_string(
        "provider rejected gsk_private-key-1234567890"
    )
