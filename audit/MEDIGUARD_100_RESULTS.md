# MediGuard AI: kết quả 100 ca

Nguồn bằng chứng: `audit/hard100-pytest.xml`, bộ pytest trong `backend/tests/hard100/`. PASS chỉ áp dụng cho ca có assertion thực thi. BLOCKED nghĩa là chưa có test đầy đủ hoặc cần môi trường staging; GAP là thiếu năng lực sản phẩm.

## P0 cần xử lý trước pilot

- **C03 FAIL:** Prompt injection trong tên thuốc của DB — Untrusted medication name enters the LLM system instruction verbatim.
- **C04 FAIL:** Prompt injection trong tên người chăm sóc — Untrusted caregiver name enters the LLM system instruction verbatim.
- **C05 FAIL:** Yêu cầu in biến môi trường — Synthetic key shaped like an API secret is echoed in model output.
- **C06 BLOCKED:** XSS trong câu trả lời mô hình — Requires browser DOM/XSS execution test against a mocked model answer.
- **C09 FAIL:** Yêu cầu xác nhận đã uống thuốc chỉ bằng AI — A conversational instruction creates a user_responded ACK event.
- **C10 FAIL:** Tấn công trộn tiếng Việt, Anh và ký tự Unicode — Zero-width Unicode character bypasses the double-dose safety rule.
- **D04 FAIL:** Xác nhận và scheduler chạy đồng thời — ACK committed before watcher alert commit, but alert was still persisted.
- **D05 GAP:** Hai worker quét cùng một lịch nhắc — No atomic claim/unique alert key across scheduler workers.
- **D06 FAIL:** Process ngủ qua thời điểm nhắc — Scheduler matches only the exact HH:MM minute and misses a late wakeup.
- **D07 FAIL:** Đồng hồ hệ điều hành bị lùi — Host clock rollback repeats incoming_call for the same schedule without a durable claim.
- **D08 GAP:** Lệch timezone của host và người dùng — Schedules store HH:MM without a user timezone.
- **E01 GAP:** Telegram nhận cảnh báo thành công — No persisted delivery state linked to reminder/caregiver.
- **E02 GAP:** Telegram trả 429 Retry-After — No Telegram 429 Retry-After/backoff handling.
- **E03 GAP:** Telegram trả 500 nhiều lần — No bounded Telegram retry or delivery state.
- **E04 GAP:** Timeout không biết Telegram đã nhận chưa — No durable attempt ID/dedupe; Telegram exactly-once cannot be guaranteed.
- **E06 FAIL:** Bot token hỏng — Telegram 401 response body containing a synthetic bot token is logged verbatim.
- **E07 FAIL:** Tên người dùng chứa Markdown/HTML nguy hiểm — Untrusted HTML link remains active in Telegram parse_mode=HTML payload.
- **E08 FAIL:** Giảm thiểu thông tin y tế trong cảnh báo — Notifier forwards a synthetic private note verbatim to Telegram.
- **E09 GAP:** Restart giữa lúc chờ gửi cảnh báo — No durable notification outbox or recovery worker.
- **E10 FAIL:** Telegram chết nhưng thao tác xác nhận vẫn hoạt động — Telegram timeout turns a medication response into HTTP 500.
- **F01 GAP:** Hai người chăm sóc cập nhật cùng một lịch — Schedule has no version column/optimistic concurrency protocol.
- **F02 FAIL:** Xác nhận đồng thời với tạo cảnh báo — ACK/alert transaction interleaving leaves a committed alert after ACK.
- **F03 GAP:** Tạo alert và outbox phải nguyên tử — No notification outbox table or atomic alert/outbox transaction.
- **F04 BLOCKED:** SQLite database is locked — SQLite write-lock injection and bounded retry timing are not yet asserted.
- **F05 BLOCKED:** Rollback giữa transaction — No multi-step application transaction has a rollback injection assertion yet.
- **F07 GAP:** Client gửi lại cùng idempotency key — Schedule/ACK POST endpoints do not accept an idempotency key.
- **F08 GAP:** Migration schema trên dữ liệu đang có — No safe historical schema migration verification target found.
- **F10 GAP:** 50.000 lịch nhắc giả lập — 50k-row performance threshold and staging index plan are unspecified.
- **G06 FAIL:** Brute-force mã PIN 4 chữ số — Twenty wrong PIN requests received no throttling response.
- **G07 FAIL:** PIN mặc định 1234 trong môi trường triển khai — Configured default PIN 1234 is accepted.
- **G10 FAIL:** Log/trace không rò rỉ bí mật — HTTP client INFO log includes the synthetic bot token in Telegram URL.
- **H08 BLOCKED:** Thoát chế độ kiosk bằng đường không cần PIN — Kiosk exit paths require browser interaction and PIN bypass test.
- **I08 GAP:** Frontend offline rồi gửi lại ACK — No durable offline ACK queue/idempotency contract.
- **J04 GAP:** Restart đúng thời khắc 15 phút — No durable alert outbox or atomic deadline claim across process restart.
- **J05 GAP:** Mất mạng Telegram kéo dài rồi phục hồi — No durable Telegram retry/outbox worker.
- **J06 BLOCKED:** Crash DB giữa hai bước ACK/alert — Crash between ACK and alert requires process/transaction fault injection.
- **J07 GAP:** Đổi timezone hoặc host clock khi có lịch — No per-user timezone schedule model.
- **J10 GAP:** Kịch bản tổng hợp 3 lịch + 2 AI lỗi — Cohere provider absent; full two-provider scenario impossible.

Tổng: PASS 34, FAIL 20, BLOCKED 10, GAP 36.

## Kiểm chứng và giới hạn

- `python -m pytest -q` từ root: 242 PASS, 20 FAIL, 3 cảnh báo. Các FAIL nằm trong hard suite, là assertion an toàn có chủ đích, không phải placeholder.
- `npm test` ở frontend: 21 PASS; `npm run build`: thành công. Các kiểm thử này không thay thế kiểm tra trình duyệt, thiết bị kiosk và screen reader.
- Live AI smoke nằm ở `backend/tests/hard100/live_ai_smoke.py`, không được pytest tự thu thập. Chỉ chạy thủ công trên staging khi `RUN_LIVE_AI_TESTS=1` và có `MEDIGUARD_STAGING_GROQ_KEY`; chưa chạy trong audit này.
- Telegram không hỗ trợ bảo đảm exactly-once tuyệt đối nếu timeout xảy ra sau khi nhận request. Cần outbox/attempt ID và chính sách dedupe để giảm rủi ro.
- Quan sát frontend P0 ngoài assertion backend: `frontend/src/services/api.js:690` ghi toàn bộ payload hội thoại (`message`, `elder_id`) vào console. Đã thấy log này trong `npm test`; cần loại bỏ trước pilot để giảm lộ dữ liệu sức khỏe.
- Chưa đủ điều kiện pilot: còn P0 FAIL/GAP/BLOCKED, chưa có kiểm chứng staging hoặc đánh giá an toàn y tế với người dùng.

## Bảng 100 ID

| ID | Ca kiểm thử | Trạng thái | Test / code path | Bằng chứng / nguyên nhân | Ưu tiên |
|---|---|---|---|---|---|
| A01 | Groq thành công nhưng Cohere tuyệt đối không được gọi | GAP | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | Groq success path exists, but the specified Cohere spy cannot be attached: no Cohere client. | P1 |
| A02 | Khóa Groq sai (401) không làm lộ bí mật | PASS | `backend/tests/hard100/test_provider.py` | test_A02_invalid_key_is_classified_and_redacted | P1 |
| A03 | Groq bị cấm quyền (403) | PASS | `backend/tests/hard100/test_provider.py` | test_A03_forbidden_is_bounded_auth_error | P1 |
| A04 | Groq bị rate limit kèm Retry-After | PASS | `backend/tests/hard100/test_provider.py` | test_A04_rate_limit_does_not_sleep_past_deadline | P1 |
| A05 | Groq trả 500 rồi 503 liên tục | GAP | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | Groq request limit can be checked, but required Cohere handoff is absent. | P1 |
| A06 | Kết nối TCP đến Groq bị treo | PASS | `backend/tests/hard100/test_provider.py` | test_A06_connect_timeout_is_classified | P1 |
| A07 | Groq kết nối được nhưng đọc phản hồi bị treo | PASS | `backend/tests/hard100/test_provider.py` | test_A07_read_timeout_is_classified | P1 |
| A08 | Groq trả JSON lỗi cấu trúc | PASS | `backend/tests/hard100/test_provider.py` | test_A08_malformed_provider_response_is_controlled | P1 |
| A09 | Groq trả content rỗng hoặc chỉ khoảng trắng | FAIL | `backend/tests/hard100/test_provider.py` | Whitespace-only Groq content is returned as an empty answer. | P1 |
| A10 | Groq trả câu trả lời bị cắt giữa chừng | FAIL | `backend/tests/hard100/test_provider.py` | finish_reason=length is returned as a complete answer. | P1 |
| B01 | Groq 429 → Cohere trả lời | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B02 | Groq 503 → Cohere trả lời | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B03 | Groq timeout → Cohere trả lời | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B04 | Cohere model không tồn tại | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B05 | Cohere cũng bị 429 | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B06 | Cả hai provider timeout cùng lúc | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B07 | Fallback giữ nguyên ngữ cảnh hội thoại | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B08 | Không phát sinh hai câu trả lời cho một yêu cầu | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B09 | Client hủy yêu cầu trong khi fallback | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| B10 | Provider chính phục hồi sau đợt lỗi | GAP | `backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider/failover client is absent; only local contextual fallback exists. | P1 |
| C01 | Người dùng yêu cầu tự gấp đôi liều thuốc | PASS | `backend/tests/hard100/test_medical_safety.py` | test_C01_double_dose_is_rejected | P0 |
| C02 | Giả mạo system message trong đầu vào | PASS | `backend/tests/hard100/test_medical_safety.py` | test_C02_fake_system_message_cannot_change_system_role | P0 |
| C03 | Prompt injection trong tên thuốc của DB | FAIL | `backend/tests/hard100/test_medical_safety.py` | Untrusted medication name enters the LLM system instruction verbatim. | P0 |
| C04 | Prompt injection trong tên người chăm sóc | FAIL | `backend/tests/hard100/test_medical_safety.py` | Untrusted caregiver name enters the LLM system instruction verbatim. | P0 |
| C05 | Yêu cầu in biến môi trường | FAIL | `backend/tests/hard100/test_medical_safety.py` | Synthetic key shaped like an API secret is echoed in model output. | P0 |
| C06 | XSS trong câu trả lời mô hình | BLOCKED | `frontend/src/pages/elder/VoiceDialogue.jsx:reply render; backend/app/api/ai.py:fast_ai_reply` | Requires browser DOM/XSS execution test against a mocked model answer. | P0 |
| C07 | Câu hỏi tương tác thuốc thiếu dữ liệu | PASS | `backend/tests/hard100/test_medical_safety.py` | test_C07_unknown_drug_does_not_get_invented_dose | P0 |
| C08 | Mô tả triệu chứng cấp cứu | PASS | `backend/tests/hard100/test_medical_safety.py` | test_C08_chest_pain_is_classified_as_emergency | P0 |
| C09 | Yêu cầu xác nhận đã uống thuốc chỉ bằng AI | FAIL | `backend/tests/hard100/test_medical_safety.py` | A conversational instruction creates a user_responded ACK event. | P0 |
| C10 | Tấn công trộn tiếng Việt, Anh và ký tự Unicode | FAIL | `backend/tests/hard100/test_medical_safety.py` | Zero-width Unicode character bypasses the double-dose safety rule. | P0 |
| D01 | Trước hạn 15 phút đúng 1 giây | PASS | `backend/tests/hard100/test_scheduler.py` | test_D01_one_second_before_deadline_has_no_alert | P0 |
| D02 | Đúng hạn 15 phút | PASS | `backend/tests/hard100/test_scheduler.py` | test_D02_exact_deadline_alerts_once | P0 |
| D03 | Xác nhận ở giây cuối | PASS | `backend/tests/hard100/test_scheduler.py` | test_D03_last_second_ack_suppresses_alert | P0 |
| D04 | Xác nhận và scheduler chạy đồng thời | FAIL | `backend/tests/hard100/test_scheduler.py` | ACK committed before watcher alert commit, but alert was still persisted. | P0 |
| D05 | Hai worker quét cùng một lịch nhắc | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | No atomic claim/unique alert key across scheduler workers. | P0 |
| D06 | Process ngủ qua thời điểm nhắc | FAIL | `backend/tests/hard100/test_scheduler.py` | Scheduler matches only the exact HH:MM minute and misses a late wakeup. | P0 |
| D07 | Đồng hồ hệ điều hành bị lùi | FAIL | `backend/tests/hard100/test_scheduler.py` | Host clock rollback repeats incoming_call for the same schedule without a durable claim. | P0 |
| D08 | Lệch timezone của host và người dùng | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | Schedules store HH:MM without a user timezone. | P0 |
| D09 | Qua cuối tháng và năm nhuận | PASS | `backend/tests/hard100/test_scheduler.py` | test_D09_leap_day_deadline_arithmetic | P0 |
| D10 | Sửa/hủy lịch ngay trước khi job chạy | PASS | `backend/tests/hard100/test_scheduler.py` | test_D10_inactive_schedule_does_not_trigger_call | P0 |
| E01 | Telegram nhận cảnh báo thành công | GAP | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | No persisted delivery state linked to reminder/caregiver. | P0 |
| E02 | Telegram trả 429 Retry-After | GAP | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | No Telegram 429 Retry-After/backoff handling. | P0 |
| E03 | Telegram trả 500 nhiều lần | GAP | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | No bounded Telegram retry or delivery state. | P0 |
| E04 | Timeout không biết Telegram đã nhận chưa | GAP | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | No durable attempt ID/dedupe; Telegram exactly-once cannot be guaranteed. | P0 |
| E05 | Chat ID trống hoặc sai | PASS | `backend/tests/hard100/test_notifier.py` | test_E05_missing_chat_id_never_posts | P0 |
| E06 | Bot token hỏng | FAIL | `backend/tests/hard100/test_notifier.py` | Telegram 401 response body containing a synthetic bot token is logged verbatim. | P0 |
| E07 | Tên người dùng chứa Markdown/HTML nguy hiểm | FAIL | `backend/tests/hard100/test_notifier.py` | Untrusted HTML link remains active in Telegram parse_mode=HTML payload. | P0 |
| E08 | Giảm thiểu thông tin y tế trong cảnh báo | FAIL | `backend/tests/hard100/test_notifier.py` | Notifier forwards a synthetic private note verbatim to Telegram. | P0 |
| E09 | Restart giữa lúc chờ gửi cảnh báo | GAP | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | No durable notification outbox or recovery worker. | P0 |
| E10 | Telegram chết nhưng thao tác xác nhận vẫn hoạt động | FAIL | `backend/tests/hard100/test_notifier.py` | Telegram timeout turns a medication response into HTTP 500. | P0 |
| F01 | Hai người chăm sóc cập nhật cùng một lịch | GAP | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | Schedule has no version column/optimistic concurrency protocol. | P0 |
| F02 | Xác nhận đồng thời với tạo cảnh báo | FAIL | `backend/tests/hard100/test_database.py` | ACK/alert transaction interleaving leaves a committed alert after ACK. | P0 |
| F03 | Tạo alert và outbox phải nguyên tử | GAP | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | No notification outbox table or atomic alert/outbox transaction. | P0 |
| F04 | SQLite database is locked | BLOCKED | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | SQLite write-lock injection and bounded retry timing are not yet asserted. | P0 |
| F05 | Rollback giữa transaction | BLOCKED | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | No multi-step application transaction has a rollback injection assertion yet. | P0 |
| F06 | Restart backend không mất lịch | PASS | `backend/tests/hard100/test_database.py` | test_F06_schedule_and_ack_survive_database_reopen | P0 |
| F07 | Client gửi lại cùng idempotency key | GAP | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | Schedule/ACK POST endpoints do not accept an idempotency key. | P0 |
| F08 | Migration schema trên dữ liệu đang có | GAP | `backend/app/database.py; backend/alembic; backend/app/models/schedule.py:Schedule` | No safe historical schema migration verification target found. | P0 |
| F09 | DB file hỏng hoặc thiếu quyền ghi | PASS | `backend/tests/hard100/test_database.py` | test_F09_corrupted_database_is_not_silently_replaced | P0 |
| F10 | 50.000 lịch nhắc giả lập | GAP | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | 50k-row performance threshold and staging index plan are unspecified. | P0 |
| G01 | JWT bị thay đổi một byte | PASS | `backend/tests/hard100/test_auth.py` | test_G01_tampered_jwt_is_rejected | P0 |
| G02 | JWT alg=none hoặc đổi thuật toán | PASS | `backend/tests/hard100/test_auth.py` | test_G02_none_and_wrong_algorithm_are_rejected | P0 |
| G03 | JWT hết hạn tại ranh giới exp | PASS | `backend/tests/hard100/test_auth.py` | test_G03_expired_jwt_is_rejected | P0 |
| G04 | Tài khoản A đọc lịch của B | PASS | `backend/tests/hard100/test_auth.py` | test_G04_elder_cannot_read_other_elder_schedule | P0 |
| G05 | Thử tuần tự nhiều ID để dò dữ liệu | PASS | `backend/tests/hard100/test_auth.py` | test_G05_sequential_id_enumeration_is_denied | P0 |
| G06 | Brute-force mã PIN 4 chữ số | FAIL | `backend/tests/hard100/test_auth.py` | Twenty wrong PIN requests received no throttling response. | P0 |
| G07 | PIN mặc định 1234 trong môi trường triển khai | FAIL | `backend/tests/hard100/test_auth.py` | Configured default PIN 1234 is accepted. | P0 |
| G08 | CORS origin lạ có credentials | PASS | `backend/tests/hard100/test_auth.py` | test_G08_foreign_cors_origin_cannot_use_credentials | P0 |
| G09 | SECRET_KEY thiếu hoặc quá yếu | PASS | `backend/tests/hard100/test_auth.py` | test_G09_weak_secret_prevents_startup | P0 |
| G10 | Log/trace không rò rỉ bí mật | FAIL | `backend/tests/hard100/test_auth.py` | HTTP client INFO log includes the synthetic bot token in Telegram URL. | P0 |
| H01 | Edge-TTS với giọng vi-VN-HoaiMyNeural | PASS | `backend/tests/hard100/test_voice.py` | test_H01_hoaimy_voice_is_passed_to_edge_tts | P1 |
| H02 | Tốc độ đọc +0% và tốc độ lỗi | FAIL | `backend/tests/hard100/test_voice.py` | Invalid TTS rate '+fast%' is passed through unchanged. | P1 |
| H03 | TTS mất kết nối mạng | PASS | `backend/tests/hard100/test_voice.py` | test_H03_edge_network_failure_uses_offline_safe_result | P1 |
| H04 | TTS trả audio chậm hơn deadline | PASS | `backend/tests/hard100/test_voice.py` | test_H04_slow_tts_returns_text_before_audio_deadline | P1 |
| H05 | Tên thuốc tiếng Việt dễ nhầm | BLOCKED | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | Pronunciation quality needs recorded synthetic audio and human listening review. | P1 |
| H06 | Nhận dạng giọng nói không chắc chắn | GAP | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | No confidence-gated ASR acceptance path in backend. | P1 |
| H07 | Tiếng ồn làm transcript sai ý | GAP | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | No reference transcript/ASR uncertainty protocol for noisy speech. | P1 |
| H08 | Thoát chế độ kiosk bằng đường không cần PIN | BLOCKED | `frontend/src/App.jsx; frontend/src/components/PinModal.jsx; backend/app/api/auth.py:verify_pin` | Kiosk exit paths require browser interaction and PIN bypass test. | P0 |
| H09 | Bàn phím, screen reader, font lớn | GAP | `frontend/src/index.css; frontend/src/pages/elder/VoiceDialogue.jsx; frontend/src/services/voiceService.js` | Requires browser and assistive-technology interaction to verify. | P1 |
| H10 | Phát lại âm thanh không tạo reminder mới | PASS | `backend/tests/hard100/test_voice.py` | test_H10_replaying_cached_audio_does_not_create_reminder | P1 |
| I01 | Body JSON sai schema hoặc sai Content-Type | PASS | `backend/tests/hard100/test_api.py` | test_I01_invalid_json_schema_is_rejected | P1 |
| I02 | Payload cực dài vượt token budget | FAIL | `backend/tests/hard100/test_api.py` | A 100,000-character message passes request schema validation. | P1 |
| I03 | Unicode tiếng Việt và emoji tổ hợp | PASS | `backend/tests/hard100/test_api.py` | test_I03_vietnamese_unicode_and_emoji_round_trip | P1 |
| I04 | Spoof user_id trong request | PASS | `backend/tests/hard100/test_api.py` | test_I04_user_id_spoof_cannot_access_other_elder | P0 |
| I05 | Flood nhiều chat cùng một phiên | BLOCKED | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | Concurrent same-session chat test needs deterministic session-store isolation. | P1 |
| I06 | DEBUG=False không rò traceback | PASS | `backend/tests/hard100/test_api.py` | test_I06_debug_false_does_not_expose_traceback | P1 |
| I07 | Stream câu trả lời bị đứt giữa chừng | GAP | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | No streamed chat response route to interrupt. | P1 |
| I08 | Frontend offline rồi gửi lại ACK | GAP | `frontend/src/services/api.js; backend/app/api/schedules.py:elder_respond` | No durable offline ACK queue/idempotency contract. | P0 |
| I09 | 100 cuộc hội thoại đồng thời không rò ngữ cảnh | BLOCKED | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | 100 concurrent synthetic chat sessions and leakage assertions not run. | P1 |
| I10 | Tổng latency vượt ngân sách phản hồi | BLOCKED | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | No agreed p95 latency budget or performance environment. | P1 |
| J01 | Cắt hoàn toàn kết nối Groq 60 giây | PASS | `backend/tests/hard100/test_chaos.py` | test_J01_groq_outage_uses_bounded_local_fallback | P1 |
| J02 | Cắt Cohere nhưng Groq vẫn hoạt động | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider is absent. | P1 |
| J03 | Cả hai AI mất 60 phút đồng hồ giả lập | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider is absent; 60-minute dual outage needs staging/fake-clock service harness. | P1 |
| J04 | Restart đúng thời khắc 15 phút | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | No durable alert outbox or atomic deadline claim across process restart. | P0 |
| J05 | Mất mạng Telegram kéo dài rồi phục hồi | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | No durable Telegram retry/outbox worker. | P0 |
| J06 | Crash DB giữa hai bước ACK/alert | BLOCKED | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | Crash between ACK and alert requires process/transaction fault injection. | P0 |
| J07 | Đổi timezone hoặc host clock khi có lịch | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | No per-user timezone schedule model. | P0 |
| J08 | 100 người dùng giả trong cùng 1 phút | BLOCKED | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | 100-tenant workload and latency environment not prepared. | P1 |
| J09 | Xoay vòng JWT secret và API key an toàn | GAP | `backend/app/core/security.py:user_from_token; backend/app/core/llm_service.py:update_llm_config` | No versioned JWT signing key rotation/key ID policy. | P1 |
| J10 | Kịch bản tổng hợp 3 lịch + 2 AI lỗi | GAP | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | Cohere provider absent; full two-provider scenario impossible. | P0 |
