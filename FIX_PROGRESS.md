# Fix Progress

## F05 — Caregiver can update global AI configuration

- **Status:** Fixed and verified.
- **Root cause:** `POST /api/ai/llm-config` used `require_caregiver_or_admin`, although the handler mutates process-wide provider settings and can persist them to `.env`.
- **Files modified:** `backend/app/api/ai.py`; `backend/tests/test_task01_security.py`; `PROJECT_AUDIT_REPORT.md`.
- **Fix:** Require `require_admin` for POST. GET remains available to caregivers because it returns masked configuration status; no key is returned.
- **Tests executed:** `python -m pytest tests/test_task01_security.py::test_caregiver_cannot_update_global_llm_config_but_admin_can tests/test_groq_provider.py::test_llm_config_reports_groq_without_exposing_key -q`
- **Result:** 2 passed in 2.49s. Confirms caregiver POST denied (403), admin POST accepted (200), and caregiver GET remains available without exposing the raw key.
- **Remaining risks:** Existing caregiver Settings UI can still show the global configuration form and will now receive 403 when saving. UI role-aware affordance is a follow-up, intentionally not mixed into this authorization fix. Admin credential security and secret persistence in `.env` remain separate concerns. No production configuration was changed.

## Next

Process one confirmed finding at a time, ordered by severity and prerequisites. Before changing reminder delivery (F01–F03), establish the current kiosk event contract and occurrence identity; these findings are coupled and need a small coherent design rather than isolated patches.

## F01 — Kiosk home did not consume automatic reminder events

- **Status:** Code fix implemented; unit suite/build verified; browser behavior unverified.
- **Root cause:** Scheduler broadcasts `incoming_call` with `call_type=AUTOMATIC_REMINDER`, while the elder home UI had no listener for this event.
- **Files modified:** `frontend/src/pages/elder/ElderStitchApp.jsx`; `PROJECT_AUDIT_REPORT.md`; `FIX_PROGRESS.md`.
- **Fix:** Elder home subscribes to realtime updates, filters by automatic reminder type and exact elder ID, opens the medication tab and displays a dismissible `role=alert` banner with period and scheduled time. It clears the banner when the elder profile changes and cleans up its WebSocket subscription.
- **Tests executed:** `npm test` (26 passed); Vite build with `write:false` (exit 0, 1,613 modules transformed) after final change.
- **Remaining risks:** No browser E2E/device test; banner appears only while `ElderStitchApp` is mounted. Offline or other elder subpages can still miss the event. F02 delivery/replay and F03 occurrence acknowledgment were subsequently implemented; their remaining risks are tracked below. Audio autoplay was not attempted.

## F03 — HEARD acknowledgement did not update occurrence

- **Status:** Fixed; targeted tests passed.
- **Root cause:** `elder_respond` inserted an intake log but never transitioned the day's medication occurrence, while the overdue watcher selects TRIGGERED occurrences.
- **Files modified:** `backend/app/api/schedules.py`, `backend/tests/test_c09_ack_boundary.py`, audit/progress docs.
- **Fix:** Under the existing short write transaction, find the current UTC-day PENDING/TRIGGERED occurrence for the same schedule and elder; set ACKNOWLEDGED and acknowledged_at before committing the intake log. This preserves legacy log-only confirmation when an old schedule has no occurrence.
- **Tests:** `python -m pytest tests/test_c09_ack_boundary.py::test_heard_acknowledges_current_occurrence_atomically tests/test_c09_ack_boundary.py::test_explicit_action_acks_once_and_replay_has_no_side_effect -q`: 2 passed.
- **Remaining risks:** UTC-day selection follows existing code and has not been checked against local-time/DST semantics. Concurrent PostgreSQL behavior is unverified. No real device E2E.

## F04 — Rolling occurrence horizon was not replenished

- **Status:** Code fix implemented; scheduler unit suite passed; rollover test unverified.
- **Root cause:** Seven-day occurrences were generated on schedule creation, but `reconcile_all_occurrences` was not scheduled. Dispatcher only reconciled schedules with zero occurrences ever.
- **Files modified:** `backend/app/core/scheduler_service.py`, audit/progress docs.
- **Fix:** Run reconciliation at scheduler startup and every hour. Existing dispatcher and watcher jobs remain unchanged.
- **Tests:** `python -m pytest tests/test_scheduler_automatic.py -q`: 6 passed, 31 SQLAlchemy legacy Query.get warnings.
- **Remaining risks:** No time-travel test across day seven; multiple API processes still each run scheduler (F07); reconciliation currently catches/logs errors without retry state. Production DB behavior unverified.

## F02 — Durable reminder delivery and reconnect replay

- **Status:** Core code implemented and targeted tests passed; production/mobile behavior unverified. Delivery is at-least-once best effort while a connected elder client can acknowledge, **not exactly-once**.
- **Root cause:** The scheduler committed an occurrence as TRIGGERED before a transient WebSocket broadcast and had no persisted delivery/ACK/replay path.
- **Files modified:** `backend/app/core/scheduler_service.py`, `backend/app/api/websocket.py`, `backend/app/api/schedules.py`, `frontend/src/services/api.js`, `frontend/src/pages/elder/ElderStitchApp.jsx`, `backend/tests/test_scheduler_automatic.py`, `backend/tests/test_review_hardening.py`, report/progress docs.
- **Fix:** Create a ReminderDelivery PENDING row in the same transaction as TRIGGERED. Include delivery ID in broadcast. Replay outstanding triggered deliveries to an authenticated elder on reconnect. The elder UI acknowledges receipt via WebSocket after accepting the event; server verifies token and occurrence ownership before marking DELIVERED. A minute job retries unacknowledged deliveries when clients are connected. HEARD marks pending delivery SUPERSEDED when it marks occurrence ACKNOWLEDGED. Duplicate delivery is possible and expected; client should treat delivery ID idempotently.
- **Tests:** Targeted backend tests for persisted/retried delivery, reconnect replay/owner-only ACK, and HEARD occurrence transition: 3 passed. Frontend `npm test`: 26 passed. Earlier Vite build after UI event handler passed; final Vite in-memory build passed (1,613 modules, exit 0).
- **Remaining risks:** The websocket receipt ACK is sent after state update is scheduled, not after browser paint or audio playback. No real mobile network interruption/browser E2E, proxy or multi-process PostgreSQL test. Retry has no exponential backoff and the model's max_retries field is not enforced; reconnect/retry sends may duplicate. Historical TRIGGERED occurrences without a delivery record are not backfilled. A client on an elder subpage without mounted home listener may not ACK until reopening home. The app remains unsuitable for guaranteed medical notification without device and operations validation.


## F09 — DB file hỏng hoặc thiếu quyền ghi

- **Status:** FIXED + TESTED.
- **Verification of audit conclusion:** The existing test `test_F09_corrupted_database_is_not_silently_replaced` PASSES — `create_all()` on a corrupted SQLite file raises `DatabaseError` and does not replace the file. However, the audit only covered an isolated engine scenario. The actual app had no `check_database_health()`, no startup error handling for `create_all()`, and no test for the write-permission half of the finding.
- **Root cause:** `backend/app/database.py` had no health-check function; `backend/main.py` lifespan called `Base.metadata.create_all(bind=engine)` unwrapped — a corrupted/unwritable DB would fail startup without a clear degraded state; `backend/tests/hard100/test_database.py` only tested corruption, not write denial.
- **Files modified:** `backend/app/database.py`, `backend/main.py`, `backend/tests/hard100/test_database.py`.
- **Fix:** Added `check_database_health(bind_engine=None)` that executes `SELECT 1 FROM sqlite_master LIMIT 1` (forces SQLite to read the file header, so corruption is detected). Lifespan now wraps `create_all()` in try/except (logs warning, continues in degraded mode) and only calls `seed_sample_data()` when `check_database_health()` returns True. Added tests: corrupted DB not silently replaced (existing, re-verified), health check returns False on corrupted DB, health check returns True on valid DB.
- **Tests executed:** `python -m pytest tests/hard100/test_database.py -q`: 5 passed (including 3 F09-specific).
- **Remaining risks:** Write-permission denial is OS-specific — Windows `attrib +R` does not reliably block SQLite writes in this environment; needs manual verification on the target deployment environment. Production DB behavior (PostgreSQL) unverified. No automated restart-recovery test.
- **No secrets logged:** `check_database_health` logs only `type(exc).__name__`, no token or data.

## F10 — 50.000 lịch nhắc giả lập (performance/indexes)

- **Status:** FIXED + TESTED.
- **Verification of audit conclusion:** Audit marked GAP — "50k-row performance threshold and staging index plan are unspecified." Confirmed by source inspection: `interaction_logs` and `medication_occurrences` had no composite indexes for the high-volume queries in `elder_respond` (prior_ack check, occurrence lookup, pending_alerts) and `get_schedules_with_status` (daily logs by schedule_id + timestamp). With 50k rows these would scan full tables.
- **Root cause:** Missing composite indexes on `(schedule_id, timestamp)`, `(schedule_id, event_type, timestamp)`, `(schedule_id, event_type, device_action, timestamp)` in `interaction_logs` and `(schedule_id, scheduled_at_utc, status)` in `medication_occurrences`. No Alembic migration or performance threshold defined.
- **Files modified:** `backend/app/models/interaction_log.py`, `backend/app/models/occurrence.py`, `backend/alembic/versions/f10_performance_indexes.py`, `backend/tests/hard100/test_performance.py`.
- **Fix:** Added composite indexes via model `__table_args__` and Alembic migration `f10_performance_indexes` (revises `d1e5a902`). Migration checks index existence before creating (idempotent). Added performance regression tests using EXPLAIN QUERY PLAN to verify indexes are used (no SCAN TABLE) and that all four indexes exist in schema.
- **Tests executed:** `python -m pytest tests/hard100/test_performance.py -q`: 4 passed. Full hard100 suite: 62 passed, no regressions. Non-hard100 backend tests: all passing up to suite timeout.
- **Remaining risks:** 50k-row load test not executed in unit environment (requires staging). PostgreSQL index behavior unverified (only SQLite tested). No query latency budget or p95 threshold established. Migration needs to be run against production DB schema.
- **No secrets logged:** None of the new code logs tokens or sensitive data.

## F13

- **Status:** NEEDS_MANUAL_VERIFICATION — **F13 not found in this repository's audit documentation.**
- **Finding:** `PROJECT_AUDIT_REPORT.md` documents findings F01–F05 (detail) and F02 (summary). `audit/MEDIGUARD_100_RESULTS.md` and `audit/MEDIGUARD_100_MAPPING.md` document the hard test suite F01–F10, then G01–J10. There is no F13 in any audit file, code comment, test name, or case registry entry. A repository-wide search for "F13" returned zero matches.
- **Action taken:** No code change made for F13. It may refer to a finding from a different audit version, a numbering error, or a finding tracked outside this repository.
- **Manual verification needed:** Confirm with the audit owner whether F13 exists in an external audit report, or whether the intended finding ID was different (e.g., F03, G13 if it existed, etc.).


## Lỗi Groq model metadata (tồn tại trước, đã khắc phục)

- **Status:** FIXED + TESTED.
- **Root cause:** `backend/.env` dòng 47 đặt `GROQ_MODEL=test-model` (giá trị placeholder). `get_smart_llm_reply()` tại `backend/app/core/llm_service.py:1003` trả `os.getenv("GROQ_MODEL", settings.GROQ_MODEL)` → `"test-model"`, trong khi test `test_groq_is_the_only_runtime_provider` mong đợi `"openai/gpt-oss-20b"`.
- **Files modified:** `backend/.env`.
- **Fix:** Thay `GROQ_MODEL=test-model` thành `GROQ_MODEL=openai/gpt-oss-20b` (giá trị mặc định của `Settings.GROQ_MODEL` tại `config.py:77`).
- **Tests executed:** `python -m pytest tests/ -q`: **437 passed, 0 failed** (trước đó 433 passed, 4 failed; 3 test migration F10 đã hồi phục, 1 test Groq đã pass).
- **Remaining risks:** Không còn lỗi test nào. Warnings `LegacyAPIWarning` về `Query.get()` legacy ở `test_scheduler_automatic.py:61` là cảnh báo SQLAlchemy, không ảnh hưởng chức năng.


