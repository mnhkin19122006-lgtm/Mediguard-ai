"""Manual staging-only Groq smoke test.

Run explicitly: RUN_LIVE_AI_TESTS=1 python -m pytest -q backend/tests/hard100/live_ai_smoke.py
Uses MEDIGUARD_STAGING_GROQ_KEY, never production patient input or Telegram.
"""

import os

import httpx
import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_AI_TESTS") != "1",
    reason="Explicit RUN_LIVE_AI_TESTS=1 is required for staging live AI smoke",
)


def test_staging_groq_chat_smoke():
    key = os.getenv("MEDIGUARD_STAGING_GROQ_KEY", "")
    model = os.getenv("MEDIGUARD_STAGING_GROQ_MODEL", "openai/gpt-oss-20b")
    if not key:
        pytest.fail("MEDIGUARD_STAGING_GROQ_KEY is required for opted-in staging smoke")
    try:
        response = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "messages": [{"role": "user", "content": "Reply with exactly: OK"}], "max_completion_tokens": 64},
            timeout=10,
        )
    except httpx.HTTPError as exc:
        pytest.fail(f"Staging Groq transport failed: {type(exc).__name__}")
    assert response.status_code == 200, f"Staging Groq returned HTTP {response.status_code}"
    assert response.json()["choices"][0]["message"]["content"].strip()
