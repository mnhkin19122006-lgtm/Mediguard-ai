import asyncio
from unittest.mock import AsyncMock, patch

from app.core.llm_service import get_smart_llm_reply


def test_J01_groq_outage_uses_bounded_local_fallback():
    with patch("app.core.llm_service.get_groq_key", return_value="gsk_synthetic_1234567890"), \
         patch("app.core.llm_service.query_groq_llm", new_callable=AsyncMock, return_value={"text": None, "error_type": "timeout"}) as groq:
        result = asyncio.run(get_smart_llm_reply("Kể chuyện vui cho bác", use_grounding=False, return_metadata=True))
    assert groq.await_count == 1
    assert result["model"] == "contextual_fallback"
    assert result["error_type"] == "timeout"
    assert result["text"]
