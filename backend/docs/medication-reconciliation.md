# Medication occurrence reconciliation (Phase 3.1)

The e13 migration adds `timezone_verified`. Existing occurrence rows receive
`false`; new occurrence rows receive `true`. Dispatch, retry, reconnect replay,
and legacy schedule dispatch exclude unverified rows. This is a deliberate
quarantine: an unreviewed future dose may not alert until it is reconciled.

Before upgrading a deployment, arrange a supervised medication reminder plan,
back up the database, and pause the scheduler. Do not infer patient timezones
from the server timezone or shift all rows by a fixed number of hours. Verify
each elder's IANA timezone and current schedule against the prescribing record.

Run the read-only report with the application's configured database connection:

```sh
python -m app.services.legacy_occurrence_reconciliation --schedule-id 123
```

`REVIEWABLE_LEGACY_PATTERN` means the stored UTC clock matches the current
schedule clock and yields a proposed converted instant. It does **not** prove
the historical schedule or timezone was the same. `MISSING_TIMEZONE`,
`AMBIGUOUS_SCHEDULE_PROVENANCE`, and `MANUAL_REVIEW_HISTORY` require clinical
and operational review. The report does not modify records.

After an authorized operator verifies one pending, unsent occurrence's original
local date, timezone, and unchanged old UTC value, they may explicitly apply:

```sh
python -m app.services.legacy_occurrence_reconciliation \
  --schedule-id 123 --apply-occurrence-id 456 \
  --expected-old-utc 2030-01-02T08:00:00 \
  --confirmed-local-date 2030-01-02 \
  --confirmed-timezone Asia/Ho_Chi_Minh
```

Apply takes a database write lock, checks all confirmations again, and commits
one transaction. It leaves the original timestamp unchanged. If conversion is
needed, it supersedes the original and creates a verified occurrence at the
correct UTC instant; if already correct, it marks the row verified. An immutable
`occurrence_reconciled` log records old/new status, old/new UTC instant, reason,
and timestamp. Repeating the same correction does not create another row.

Rows with delivery activity, acknowledgments, unclear dates, or changed
schedules are refused and need a separately reviewed disposition. Do not
manually clear `timezone_verified` or update timestamps to bypass the review.
Resume the scheduler only after all imminent doses have an approved plan and
the dry-run report has been reviewed. Validate caregiver and elder displays
against the patient's local time.
