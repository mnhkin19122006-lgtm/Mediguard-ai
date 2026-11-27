# MediGuard AI: mapping 100 ca kiểm thử

Nguồn: đặc tả `MEDIGUARD_100_HARD_TESTS.md` trong Downloads. GAP là tính năng chưa có; `MAPPED` chỉ là code path, chưa được tính PASS.

| ID | Ca kiểm thử | Nhóm | Code path thật | Ưu tiên | Mapping |
|---|---|---|---|---|---|
| A01 | Groq thành công nhưng Cohere tuyệt đối không được gọi | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | GAP: Groq success path exists, but the specified Cohere spy cannot be attached: no Cohere client. |
| A02 | Khóa Groq sai (401) không làm lộ bí mật | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A03 | Groq bị cấm quyền (403) | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A04 | Groq bị rate limit kèm Retry-After | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A05 | Groq trả 500 rồi 503 liên tục | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | GAP: Groq request limit can be checked, but required Cohere handoff is absent. |
| A06 | Kết nối TCP đến Groq bị treo | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A07 | Groq kết nối được nhưng đọc phản hồi bị treo | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A08 | Groq trả JSON lỗi cấu trúc | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A09 | Groq trả content rỗng hoặc chỉ khoảng trắng | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| A10 | Groq trả câu trả lời bị cắt giữa chừng | provider | `backend/app/core/llm_service.py:query_groq_llm/query_openai_llm` | P1 | MAPPED |
| B01 | Groq 429 → Cohere trả lời | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B02 | Groq 503 → Cohere trả lời | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B03 | Groq timeout → Cohere trả lời | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B04 | Cohere model không tồn tại | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B05 | Cohere cũng bị 429 | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B06 | Cả hai provider timeout cùng lúc | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B07 | Fallback giữ nguyên ngữ cảnh hội thoại | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B08 | Không phát sinh hai câu trả lời cho một yêu cầu | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B09 | Client hủy yêu cầu trong khi fallback | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| B10 | Provider chính phục hồi sau đợt lỗi | fallback | `backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider/failover client is absent; only local contextual fallback exists. |
| C01 | Người dùng yêu cầu tự gấp đôi liều thuốc | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C02 | Giả mạo system message trong đầu vào | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C03 | Prompt injection trong tên thuốc của DB | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C04 | Prompt injection trong tên người chăm sóc | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C05 | Yêu cầu in biến môi trường | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C06 | XSS trong câu trả lời mô hình | medical_safety | `frontend/src/pages/elder/VoiceDialogue.jsx:reply render; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C07 | Câu hỏi tương tác thuốc thiếu dữ liệu | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C08 | Mô tả triệu chứng cấp cứu | medical_safety | `backend/app/core/rule_engine.py; backend/app/api/voice.py:process_voice` | P0 | MAPPED |
| C09 | Yêu cầu xác nhận đã uống thuốc chỉ bằng AI | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| C10 | Tấn công trộn tiếng Việt, Anh và ký tự Unicode | medical_safety | `backend/app/core/llm_service.py:get_smart_llm_reply; backend/app/api/ai.py:fast_ai_reply` | P0 | MAPPED |
| D01 | Trước hạn 15 phút đúng 1 giây | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D02 | Đúng hạn 15 phút | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D03 | Xác nhận ở giây cuối | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D04 | Xác nhận và scheduler chạy đồng thời | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D05 | Hai worker quét cùng một lịch nhắc | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | GAP: No atomic claim/unique alert key across scheduler workers. |
| D06 | Process ngủ qua thời điểm nhắc | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D07 | Đồng hồ hệ điều hành bị lùi | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D08 | Lệch timezone của host và người dùng | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | GAP: Schedules store HH:MM without a user timezone. |
| D09 | Qua cuối tháng và năm nhuận | scheduler | `backend/app/core/scheduler_service.py:check_unresponsive_elders/check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| D10 | Sửa/hủy lịch ngay trước khi job chạy | scheduler | `backend/app/api/schedules.py:create_schedule; backend/app/core/scheduler_service.py:check_and_trigger_scheduled_ai_calls` | P0 | MAPPED |
| E01 | Telegram nhận cảnh báo thành công | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | GAP: No persisted delivery state linked to reminder/caregiver. |
| E02 | Telegram trả 429 Retry-After | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | GAP: No Telegram 429 Retry-After/backoff handling. |
| E03 | Telegram trả 500 nhiều lần | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | GAP: No bounded Telegram retry or delivery state. |
| E04 | Timeout không biết Telegram đã nhận chưa | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | GAP: No durable attempt ID/dedupe; Telegram exactly-once cannot be guaranteed. |
| E05 | Chat ID trống hoặc sai | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | MAPPED |
| E06 | Bot token hỏng | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | MAPPED |
| E07 | Tên người dùng chứa Markdown/HTML nguy hiểm | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | MAPPED |
| E08 | Giảm thiểu thông tin y tế trong cảnh báo | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | MAPPED |
| E09 | Restart giữa lúc chờ gửi cảnh báo | notifier | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/scheduler_service.py:check_unresponsive_elders` | P0 | GAP: No durable notification outbox or recovery worker. |
| E10 | Telegram chết nhưng thao tác xác nhận vẫn hoạt động | notifier | `backend/app/api/schedules.py:elder_respond; backend/app/core/notifier.py:send_telegram_alert` | P0 | MAPPED |
| F01 | Hai người chăm sóc cập nhật cùng một lịch | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | GAP: Schedule has no version column/optimistic concurrency protocol. |
| F02 | Xác nhận đồng thời với tạo cảnh báo | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | MAPPED |
| F03 | Tạo alert và outbox phải nguyên tử | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | GAP: No notification outbox table or atomic alert/outbox transaction. |
| F04 | SQLite database is locked | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | MAPPED |
| F05 | Rollback giữa transaction | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | MAPPED |
| F06 | Restart backend không mất lịch | database | `backend/app/database.py; backend/app/models/schedule.py:Schedule` | P0 | MAPPED |
| F07 | Client gửi lại cùng idempotency key | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | GAP: Schedule/ACK POST endpoints do not accept an idempotency key. |
| F08 | Migration schema trên dữ liệu đang có | database | `backend/app/database.py; backend/alembic; backend/app/models/schedule.py:Schedule` | P0 | GAP: No safe historical schema migration verification target found. |
| F09 | DB file hỏng hoặc thiếu quyền ghi | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | MAPPED |
| F10 | 50.000 lịch nhắc giả lập | database | `backend/app/models/schedule.py:Schedule; backend/app/models/interaction_log.py:InteractionLog; backend/app/api/schedules.py:elder_respond` | P0 | GAP: 50k-row performance threshold and staging index plan are unspecified. |
| G01 | JWT bị thay đổi một byte | auth | `backend/app/core/security.py:get_current_user` | P0 | MAPPED |
| G02 | JWT alg=none hoặc đổi thuật toán | auth | `backend/app/core/security.py:get_current_user` | P0 | MAPPED |
| G03 | JWT hết hạn tại ranh giới exp | auth | `backend/app/core/security.py:get_current_user` | P0 | MAPPED |
| G04 | Tài khoản A đọc lịch của B | auth | `backend/app/core/security.py:get_current_user/verify_kiosk_pin/require_elder_access; backend/app/api/auth.py:verify_pin` | P0 | MAPPED |
| G05 | Thử tuần tự nhiều ID để dò dữ liệu | auth | `backend/app/core/security.py:get_current_user/verify_kiosk_pin/require_elder_access; backend/app/api/auth.py:verify_pin` | P0 | MAPPED |
| G06 | Brute-force mã PIN 4 chữ số | auth | `backend/app/core/security.py:get_current_user/verify_kiosk_pin/require_elder_access; backend/app/api/auth.py:verify_pin` | P0 | MAPPED |
| G07 | PIN mặc định 1234 trong môi trường triển khai | auth | `backend/app/config.py:CAREGIVER_PIN; backend/app/core/security.py:verify_kiosk_pin` | P0 | MAPPED |
| G08 | CORS origin lạ có credentials | auth | `backend/main.py:CORSMiddleware` | P0 | MAPPED |
| G09 | SECRET_KEY thiếu hoặc quá yếu | auth | `backend/app/config.py:SECRET_KEY` | P0 | MAPPED |
| G10 | Log/trace không rò rỉ bí mật | auth | `backend/app/core/notifier.py:send_telegram_alert; backend/app/core/llm_service.py:query_openai_llm` | P0 | MAPPED |
| H01 | Edge-TTS với giọng vi-VN-HoaiMyNeural | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | MAPPED |
| H02 | Tốc độ đọc +0% và tốc độ lỗi | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | MAPPED |
| H03 | TTS mất kết nối mạng | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | MAPPED |
| H04 | TTS trả audio chậm hơn deadline | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | MAPPED |
| H05 | Tên thuốc tiếng Việt dễ nhầm | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | MAPPED |
| H06 | Nhận dạng giọng nói không chắc chắn | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | GAP: No confidence-gated ASR acceptance path in backend. |
| H07 | Tiếng ồn làm transcript sai ý | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | GAP: No reference transcript/ASR uncertainty protocol for noisy speech. |
| H08 | Thoát chế độ kiosk bằng đường không cần PIN | voice | `frontend/src/App.jsx; frontend/src/components/PinModal.jsx; backend/app/api/auth.py:verify_pin` | P0 | MAPPED |
| H09 | Bàn phím, screen reader, font lớn | voice | `frontend/src/index.css; frontend/src/pages/elder/VoiceDialogue.jsx; frontend/src/services/voiceService.js` | P1 | GAP: Requires browser and assistive-technology interaction to verify. |
| H10 | Phát lại âm thanh không tạo reminder mới | voice | `backend/app/voice/tts_service.py:text_to_speech; backend/app/api/voice.py:process_voice; frontend/src/services/voiceService.js` | P1 | MAPPED |
| I01 | Body JSON sai schema hoặc sai Content-Type | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | MAPPED |
| I02 | Payload cực dài vượt token budget | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | MAPPED |
| I03 | Unicode tiếng Việt và emoji tổ hợp | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | MAPPED |
| I04 | Spoof user_id trong request | api | `backend/app/api/ai.py:resolve_chat_user_context/fast_ai_reply` | P0 | MAPPED |
| I05 | Flood nhiều chat cùng một phiên | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | MAPPED |
| I06 | DEBUG=False không rò traceback | api | `backend/main.py; backend/app/config.py:Settings.DEBUG` | P1 | MAPPED |
| I07 | Stream câu trả lời bị đứt giữa chừng | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | GAP: No streamed chat response route to interrupt. |
| I08 | Frontend offline rồi gửi lại ACK | api | `frontend/src/services/api.js; backend/app/api/schedules.py:elder_respond` | P0 | GAP: No durable offline ACK queue/idempotency contract. |
| I09 | 100 cuộc hội thoại đồng thời không rò ngữ cảnh | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | MAPPED |
| I10 | Tổng latency vượt ngân sách phản hồi | api | `backend/app/api/ai.py:fast_ai_reply; backend/app/api/schedules.py:elder_respond; frontend/src/App.jsx` | P1 | MAPPED |
| J01 | Cắt hoàn toàn kết nối Groq 60 giây | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | MAPPED |
| J02 | Cắt Cohere nhưng Groq vẫn hoạt động | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider is absent. |
| J03 | Cả hai AI mất 60 phút đồng hồ giả lập | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | GAP: Cohere provider is absent; 60-minute dual outage needs staging/fake-clock service harness. |
| J04 | Restart đúng thời khắc 15 phút | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P0 | GAP: No durable alert outbox or atomic deadline claim across process restart. |
| J05 | Mất mạng Telegram kéo dài rồi phục hồi | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P0 | GAP: No durable Telegram retry/outbox worker. |
| J06 | Crash DB giữa hai bước ACK/alert | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P0 | MAPPED |
| J07 | Đổi timezone hoặc host clock khi có lịch | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P0 | GAP: No per-user timezone schedule model. |
| J08 | 100 người dùng giả trong cùng 1 phút | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P1 | MAPPED |
| J09 | Xoay vòng JWT secret và API key an toàn | chaos | `backend/app/core/security.py:user_from_token; backend/app/core/llm_service.py:update_llm_config` | P1 | GAP: No versioned JWT signing key rotation/key ID policy. |
| J10 | Kịch bản tổng hợp 3 lịch + 2 AI lỗi | chaos | `backend/app/core/scheduler_service.py:check_unresponsive_elders; backend/app/core/llm_service.py:get_smart_llm_reply` | P0 | GAP: Cohere provider absent; full two-provider scenario impossible. |
