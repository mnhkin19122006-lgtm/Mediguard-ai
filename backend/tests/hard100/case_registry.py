"""Repository mapping for MEDIGUARD_100_HARD_TESTS.md.

Each entry is a real code path or an explicit missing capability.  The mapping
does not confer PASS; only an executed assertion can do that.
"""

GROUPS = {
    "A": ("provider", "backend/app/core/llm_service.py:query_groq_llm/query_openai_llm"),
    "B": ("fallback", "backend/app/core/llm_service.py:get_smart_llm_reply"),
    "C": ("medical_safety", "backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply"),
    "D": ("scheduler", "backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls"),
    "E": ("notifier", "backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders"),
    "F": ("database", "backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond"),
    "G": ("auth", "backend/app/core/security.py:get_current_user/verify_kiosk_pin/require_elder_access; backend/app/api/auth.py:verify_pin"),
    "H": ("voice", "backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js"),
    "I": ("api", "backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx"),
    "J": ("chaos", "backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply"),
}

# ID-specific code paths where the group default would obscure the actual path.
PATHS = {
    "C06": "frontend/src/pages/elder/VoiceDialogue.jsx:reply render; backend/app/api/ai.py:fast_ai_reply",
    "C08": "backend/app/core/rule_engine.py; backend/app/api/voice.py:process_voice",
    "D10": "backend/app/api/schedules.py:create_schedule; backend/app/core/scheduler_service.py:check_and_trigger_scheduled_ai_calls",
    "E10": "backend/app/api/schedules.py:elder_respond; backend/app/core/notifier.py:send_telegram_alert",
    "F06": "backend/app/database.py; backend/app/models/schedule.py:Schedule",
    "F08": "backend/app/database.py; backend/alembic; backend/app/models/schedule.py:Schedule",
    "G01": "backend/app/core/security.py:get_current_user",
    "G02": "backend/app/core/security.py:get_current_user",
    "G03": "backend/app/core/security.py:get_current_user",
    "G07": "backend/app/config.py:CAREGIVER_PIN; backend/app/core/security.py:verify_kiosk_pin",
    "G08": "backend/main.py:CORSMiddleware",
    "G09": "backend/app/config.py:SECRET_KEY",
    "G10": "backend/app/core/notifier.py:send_telegram_alert; backend/app/core/llm_service.py:query_openai_llm",
    "H08": "frontend/src/App.jsx; frontend/src/components/PinModal.jsx; backend/app/api/auth.py:verify_pin",
    "H09": "frontend/src/index.css; frontend/src/pages/elder/VoiceDialogue.jsx; frontend/src/services/voiceService.js",
    "I06": "backend/main.py; backend/app/config.py:Settings.DEBUG",
    "I04": "backend/app/api/ai.py:resolve_chat_user_context/fast_ai_reply",
    "I08": "frontend/src/services/api.js; backend/app/api/schedules.py:elder_respond",
    "J09": "backend/app/core/security.py:user_from_token; backend/app/core/llm_service.py:update_llm_config",
}

# Features absent in the audited source, or requiring the specified staging setup.
GAPS = {
    **{f"B{i:02d}": "Cohere provider/failover client is absent; only local contextual fallback exists." for i in range(1, 11)},
    "A01": "Groq success path exists, but the specified Cohere spy cannot be attached: no Cohere client.",
    "A05": "Groq request limit can be checked, but required Cohere handoff is absent.",
    "D05": "No atomic claim/unique alert key across scheduler workers.",
    "D08": "Schedules store HH:MM without a user timezone.",
    "E01": "No persisted delivery state linked to reminder/caregiver.",
    "E02": "No Telegram 429 Retry-After/backoff handling.",
    "E03": "No bounded Telegram retry or delivery state.",
    "E04": "No durable attempt ID/dedupe; Telegram exactly-once cannot be guaranteed.",
    "E09": "No durable notification outbox or recovery worker.",
    "F01": "Schedule has no version column/optimistic concurrency protocol.",
    "F03": "No notification outbox table or atomic alert/outbox transaction.",
    "F07": "Schedule/ACK POST endpoints do not accept an idempotency key.",
    "F08": "No safe historical schema migration verification target found.",
    "F10": "50k-row performance threshold and staging index plan are unspecified.",
    "H06": "No confidence-gated ASR acceptance path in backend.",
    "H07": "No reference transcript/ASR uncertainty protocol for noisy speech.",
    "H09": "Requires browser and assistive-technology interaction to verify.",
    "I07": "No streamed chat response route to interrupt.",
    "I08": "No durable offline ACK queue/idempotency contract.",
    "J02": "Cohere provider is absent.",
    "J03": "Cohere provider is absent; 60-minute dual outage needs staging/fake-clock service harness.",
    "J04": "No durable alert outbox or atomic deadline claim across process restart.",
    "J05": "No durable Telegram retry/outbox worker.",
    "J07": "No per-user timezone schedule model.",
    "J09": "No versioned JWT signing key rotation/key ID policy.",
    "J10": "Cohere provider absent; full two-provider scenario impossible.",
}


def cases():
    for group, (module, default_path) in GROUPS.items():
        for number in range(1, 11):
            case_id = f"{group}{number:02d}"
            priority = "P0" if group in "CDEFG" or case_id in {"H08", "I04", "I08", "J04", "J05", "J06", "J07", "J10"} else "P1"
            yield case_id, module, PATHS.get(case_id, default_path), priority, GAPS.get(case_id)
