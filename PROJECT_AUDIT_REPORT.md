# MediGuard AI — Technical Audit Report

Audit date: 2026-10-29. Source code was not changed.

## Executive summary

Production readiness: NOT READY for safety-critical medication adherence or clinical use. Confirmed concerns include missing durable reminder delivery, no frontend handler for the scheduler incoming_call event, intake confirmation not updating occurrence state, caregiver access to global AI configuration, and an inconsistent local SQLite artifact. Local database findings are not evidence about production.

## Architecture

```mermaid
flowchart LR
 U[Patient / caregiver] --> FE[React + Vite]
 FE -->|REST| API[FastAPI]
 FE -->|WebSocket| WS[In-process connection manager]
 API --> DB[(SQLAlchemy SQLite/PostgreSQL)]
 API --> FS[(Local JSON and files)]
 API --> AI[Groq/Gemini/OpenAI]
 S[APScheduler per API process] --> O[Medication occurrences]
 O -->|incoming_call broadcast| WS --> K[Kiosk]
 API --> Q[QR visit-share snapshots] --> DB
 C[Celery] --> W[Call scheduler stub]
```

## Remediation status (2026-10-29)

### F05 — Caregiver can update global AI provider configuration

**Status: FIXED; regression tests passed.** Root cause was `POST /api/ai/llm-config` using `require_caregiver_or_admin` despite mutating process-wide configuration and persisting secrets/model to `.env`. The endpoint now requires `require_admin`; caregiver GET remains available and only returns masked status. Files changed: `backend/app/api/ai.py` and `backend/tests/test_task01_security.py`. Verification: targeted pytest for caregiver/admin POST and existing masked GET test: **2 passed in 2.49s**. Remaining risk: caregiver Settings UI still offers the form and save receives 403; UI role-specific presentation is a separate follow-up. No production settings were changed.

### F01 — Automatic reminder event not consumed by kiosk home

**Status:** Code fix implemented; 
pm test` 26/26 and Vite in-memory build passed. `ElderStitchApp` now filters `incoming_call` for the active elder and `AUTOMATIC_REMINDER`, opens the medication tab and displays a dismissible accessible alert. The subscription is cleaned up and the banner resets on elder change. This only covers a connected kiosk while the elder home component is mounted. Browser/device behavior remains unverified; durable delivery/replay (F02) and occurrence acknowledgment (F03) remain open.

### F03 — HEARD occurrence state

**Fixed, targeted tests 2/2 passed.** The HEARD route now marks the current UTC-day PENDING/TRIGGERED occurrence ACKNOWLEDGED with timestamp in the same transaction as the intake log. Legacy schedules without an occurrence retain prior log behavior. Local-time/DST and PostgreSQL concurrency remain unverified.

### F04 — Rolling horizon

**Code fix implemented, scheduler suite 6/6 passed.** Reconciliation now runs at scheduler startup and hourly. Rollover past day seven and multi-process scheduling remain unverified.

### F02 — Durable reminder delivery

**Core code implemented; targeted tests 3/3 passed, frontend suite 26/26 passed; production/mobile unverified.** Dispatcher now commits ReminderDelivery with TRIGGERED occurrence, retries pending deliveries, and replays them to the authenticated elder on reconnect. WebSocket ACK checks that the elder owns the occurrence before marking DELIVERED. HEARD supersedes an outstanding delivery. This is at-least-once best effort and can duplicate; it does not prove exactly-once delivery or that the patient saw/heard the reminder. Remaining gaps: no device E2E, no multi-process PostgreSQL test, no backfill of historical triggered rows, no client handler on subpages, and no retry backoff/cap policy.
