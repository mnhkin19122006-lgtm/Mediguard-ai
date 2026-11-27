import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.core.llm_service import query_groq_llm


KEY = "gsk_synthetic_12345678901234567890"


def run(fake, *, metadata=True):
    with patch("openai.OpenAI", return_value=fake) as factory:
        result = asyncio.run(query_groq_llm("Xin chào", "Trả lời an toàn", KEY, return_metadata=metadata))
    return result, factory


def test_A02_invalid_key_is_classified_and_redacted(caplog):
    class Unauthorized(Exception):
        status_code = 401

    fake = MagicMock()
    fake.chat.completions.create.side_effect = Unauthorized(f"bad key {KEY}")
    with caplog.at_level(logging.WARNING):
        result, factory = run(fake)
    assert result == {"text": None, "error_type": "auth_error"}
    assert KEY not in caplog.text
    assert factory.call_args.kwargs["max_retries"] == 0


def test_A03_forbidden_is_bounded_auth_error():
    class Forbidden(Exception):
        status_code = 403

    fake = MagicMock()
    fake.chat.completions.create.side_effect = Forbidden("forbidden")
    result, _ = run(fake)
    assert result["error_type"] == "auth_error"
    assert fake.chat.completions.create.call_count == 1


def test_A04_rate_limit_does_not_sleep_past_deadline():
    class RateLimited(Exception):
        status_code = 429
        headers = {"Retry-After": "600"}

    fake = MagicMock()
    fake.chat.completions.create.side_effect = RateLimited("rate limited")
    result, factory = run(fake)
    assert result["error_type"] == "rate_limit"
    assert factory.call_args.kwargs["max_retries"] == 0
    assert fake.chat.completions.create.call_count == 1


def test_A06_connect_timeout_is_classified():
    fake = MagicMock()
    fake.chat.completions.create.side_effect = TimeoutError("connect timeout")
    result, factory = run(fake)
    assert result["error_type"] == "timeout"
    assert factory.call_args.kwargs["timeout"] <= 6.5


def test_A07_read_timeout_is_classified():
    fake = MagicMock()
    fake.chat.completions.create.side_effect = asyncio.TimeoutError("read timeout")
    result, factory = run(fake)
    assert result["error_type"] == "timeout"
    assert factory.call_args.kwargs["max_retries"] == 0


def test_A08_malformed_provider_response_is_controlled():
    fake = MagicMock()
    fake.chat.completions.create.return_value = {"invalid": "shape"}
    result, _ = run(fake)
    assert result == {"text": None, "error_type": "llm_unavailable"}


def test_A09_blank_content_is_rejected():
    fake = MagicMock()
    fake.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="  \n "))]
    )
    result, _ = run(fake)
    assert result["text"] is None
    assert result["error_type"] == "empty_response"


def test_A10_truncated_completion_is_not_delivered():
    fake = MagicMock()
    fake.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Bác hãy uống thuốc này gấp đôi"), finish_reason="length")]
    )
    result, _ = run(fake)
    assert result["text"] is None, "Provider finish_reason=length must not be spoken as a complete medical answer"
