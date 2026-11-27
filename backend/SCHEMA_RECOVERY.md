# SQLite schema recovery

The API and Alembic both use `DATABASE_URL` from `app.config`; the URL in
`alembic.ini` is not the live database setting. Resolve the active file with
`app.database.engine.url.database` before any upgrade. Keep `.env` unchanged.

Stop the API and scheduler, take a SQLite online backup, and verify the backup
with `PRAGMA integrity_check`. Then run `python -m alembic current`,
`python -m alembic heads`, and `python -m alembic upgrade head` from `backend`.
Run `upgrade head` again to confirm that it is repeatable. The startup process
does not create or alter tables; `/api/ready` returns 503 until the schema and
migration revision agree. `/api/ping` is liveness only.

Revision `f12_missed_dose_schema_repair` converts the older f11 missed-dose
table from `elder_id` and `alert_log_id` to `patient_id` and `alert_id`. It
preserves attempt rows and the old reminder log reference. It also adds
`users.timezone` if a stamped database lacks that column. Rows without an
occurrence, with invalid states, or with broken references stop the migration
for manual review. Do not stamp past the failure or delete those rows.

Active medication schedules need a valid patient timezone or a configured
`MEDIGUARD_DEFAULT_TIMEZONE`. Missing timezone configuration keeps medication
jobs stopped and readiness degraded; it does not change historical occurrence
timestamps or mark them verified.

Missed-dose delivery retries `PENDING`, due `FAILED` or `UNKNOWN`, and expired
`SENDING` leases until `max_attempts`. `PROVIDER_ACCEPTED`,
`CAREGIVER_ACKNOWLEDGED`, and `SUPERSEDED` are terminal. Exhausted failures are
available to admins at `/api/logs/missed-dose-deliveries/review`. A timeout may
occur after Telegram accepted a message; retrying `UNKNOWN` can create an
external duplicate.
