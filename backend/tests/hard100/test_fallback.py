"""Diagnostic for B01-B10 GAP: current fallback is local, not Cohere."""

import asyncio
from unittest.mock import AsyncMock, patch

from app.core.llm_service import get_smart_llm_reply


def test_existing_fallback_is_local_contextual_engine():
    with patch("app.core.llm_service.get_groq_key", return_value=""), \
         patch("app.core.llm_service.query_groq_llm", new_callable=AsyncMock) as groq:
        result = asyncio.run(get_smart_llm_reply("Kể chuyện vui cho bác", use_grounding=False, return_metadata=True))
    groq.assert_not_awaited()
    assert result["model"] == "contextual_fallback"
    assert result["text"]
