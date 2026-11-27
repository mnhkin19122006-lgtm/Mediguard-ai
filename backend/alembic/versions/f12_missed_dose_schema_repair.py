"""Repair the pre-Phase-4 missed dose table stamped at f11.

The old table used elder_id/alert_log_id and lacked channel, claim token,
provider metadata and updated_at. This revision copies every compatible row,
including attempt history and reminder provenance, into the canonical schema.
Rows without an occurrence cannot be safely assigned a delivery identity, so
the migration aborts for manual review instead of discarding them.

Revision ID: f12_missed_dose_schema_repair
Revises: f11_missed_dose_delivery
"""
from alembic import op
import sqlalchemy as sa

revision = "f12_missed_dose_schema_repair"
down_revision = "f11_missed_dose_delivery"
branch_labels = None
depends_on = None

CANONICAL = {"patient_id", "alert_id", "channel", "claim_token", "provider_metadata", "updated_at"}
LEGACY = {"elder_id", "alert_log_id", "reminder_log_id", "occurrence_id", "status", "attempts", "max_attempts", "created_at"}
ALLOWED = ("PENDING", "SENDING", "PROVIDER_ACCEPTED", "FAILED", "UNKNOWN",
           "CAREGIVER_ACKNOWLEDGED", "SUPERSEDED")


def _create_tables():
    op.create_table(
        "missed_dose_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("occurrence_id", sa.Integer(), sa.ForeignKey("medication_occurrences.id"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("alert_id", sa.Integer(), sa.ForeignKey("interaction_logs.id"), nullable=False),
        sa.Column("legacy_reminder_log_id", sa.Integer(), sa.ForeignKey("interaction_logs.id")),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime()),
        sa.Column("lease_until", sa.DateTime()),
        sa.Column("claim_token", sa.String(36)),
        sa.Column("failure_code", sa.String(64)),
        sa.Column("provider_metadata", sa.String(255)),
        sa.Column("accepted_at", sa.DateTime()),
        sa.Column("acknowledged_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("occurrence_id", "channel", name="uq_missed_dose_occurrence_channel"),
        sa.UniqueConstraint("alert_id", name="uq_missed_dose_alert"),
        sa.UniqueConstraint("legacy_reminder_log_id", name="uq_missed_dose_legacy_reminder"),
        sa.CheckConstraint("status IN ('PENDING','SENDING','PROVIDER_ACCEPTED','FAILED','UNKNOWN','CAREGIVER_ACKNOWLEDGED','SUPERSEDED')", name="ck_missed_dose_status"),
        sa.CheckConstraint("attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts", name="ck_missed_dose_attempt_bounds"),
    )
    op.create_index("ix_missed_dose_retry", "missed_dose_deliveries", ["status", "next_attempt_at"])
    op.create_index("ix_missed_dose_lease", "missed_dose_deliveries", ["status", "lease_until"])
    op.create_table(
        "missed_dose_delivery_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("delivery_id", sa.Integer(), sa.ForeignKey("missed_dose_deliveries.id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime()),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("failure_code", sa.String(64)),
        sa.UniqueConstraint("delivery_id", "attempt_number", name="uq_missed_dose_attempt"),
        sa.CheckConstraint("outcome IN ('SENDING','PROVIDER_ACCEPTED','FAILED','UNKNOWN','SUPERSEDED')", name="ck_missed_dose_attempt_outcome"),
    )
    op.create_index("ix_missed_dose_delivery_attempts_delivery_id", "missed_dose_delivery_attempts", ["delivery_id"])


def upgrade():
    if op.get_context().as_sql:
        # Offline SQL cannot inspect a legacy table safely. Use online upgrade.
        raise RuntimeError("f12 requires an online schema inspection")
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    names = set(inspector.get_table_names())
    if "missed_dose_deliveries" not in names:
        raise RuntimeError("missed_dose_deliveries is missing; inspect migration history")
    missing_timezone = "timezone" not in {c["name"] for c in inspector.get_columns("users")}
    columns = {c["name"] for c in inspector.get_columns("missed_dose_deliveries")}
    if CANONICAL <= columns:
        if missing_timezone:
            op.add_column("users", sa.Column("timezone", sa.String(64), nullable=True))
        if "legacy_reminder_log_id" not in columns:
            op.add_column("missed_dose_deliveries", sa.Column(
                "legacy_reminder_log_id", sa.Integer(), sa.ForeignKey("interaction_logs.id")))
        unique_names = {item["name"] for item in inspector.get_unique_constraints("missed_dose_deliveries")}
        index_names = {item["name"] for item in inspector.get_indexes("missed_dose_deliveries")}
        if "uq_missed_dose_legacy_reminder" not in unique_names | index_names:
            op.create_index("uq_missed_dose_legacy_reminder", "missed_dose_deliveries",
                            ["legacy_reminder_log_id"], unique=True)
        return
    if not LEGACY <= columns:
        raise RuntimeError("Unrecognized missed-dose schema; manual reconciliation required")
    if bind.dialect.name != "sqlite":
        raise RuntimeError("Legacy missed-dose rebuild requires a reviewed PostgreSQL migration")
    invalid = bind.execute(sa.text(
        "SELECT count(*) FROM missed_dose_deliveries WHERE occurrence_id IS NULL "
        "OR alert_log_id IS NULL OR elder_id IS NULL OR attempts < 0 "
        "OR max_attempts < 1 OR attempts > max_attempts "
        "OR status NOT IN ('PENDING','SENDING','PROVIDER_ACCEPTED','FAILED','UNKNOWN','CAREGIVER_ACKNOWLEDGED','SUPERSEDED')"
    )).scalar_one()
    if invalid:
        raise RuntimeError(f"{invalid} legacy missed-dose rows require manual review; no data changed")
    orphaned = bind.execute(sa.text(
        "SELECT count(*) FROM missed_dose_deliveries d "
        "LEFT JOIN medication_occurrences o ON o.id=d.occurrence_id "
        "LEFT JOIN users u ON u.id=d.elder_id "
        "LEFT JOIN interaction_logs a ON a.id=d.alert_log_id "
        "LEFT JOIN interaction_logs r ON r.id=d.reminder_log_id "
        "WHERE o.id IS NULL OR u.id IS NULL OR a.id IS NULL "
        "OR (d.reminder_log_id IS NOT NULL AND r.id IS NULL)"
    )).scalar_one()
    if orphaned:
        raise RuntimeError(f"{orphaned} legacy missed-dose rows have broken references; no data changed")
    if "missed_dose_delivery_attempts" not in names:
        raise RuntimeError("Legacy attempt table missing; no data changed")
    invalid_attempts = bind.execute(sa.text(
        "SELECT count(*) FROM missed_dose_delivery_attempts WHERE outcome NOT IN "
        "('SENDING','PROVIDER_ACCEPTED','FAILED','UNKNOWN','SUPERSEDED')"
    )).scalar_one()
    if invalid_attempts:
        raise RuntimeError(f"{invalid_attempts} legacy attempts require manual review; no data changed")
    orphaned_attempts = bind.execute(sa.text(
        "SELECT count(*) FROM missed_dose_delivery_attempts a "
        "LEFT JOIN missed_dose_deliveries d ON d.id=a.delivery_id WHERE d.id IS NULL"
    )).scalar_one()
    if orphaned_attempts:
        raise RuntimeError(f"{orphaned_attempts} legacy attempts have no delivery; no data changed")

    if missing_timezone:
        op.add_column("users", sa.Column("timezone", sa.String(64), nullable=True))

    attempt_indexes = {index["name"] for index in inspector.get_indexes("missed_dose_delivery_attempts")}
    if "ix_missed_dose_delivery_attempts_delivery_id" in attempt_indexes:
        op.drop_index("ix_missed_dose_delivery_attempts_delivery_id", table_name="missed_dose_delivery_attempts")
    op.rename_table("missed_dose_delivery_attempts", "missed_dose_delivery_attempts_f12_old")
    op.rename_table("missed_dose_deliveries", "missed_dose_deliveries_f12_old")
    _create_tables()
    bind.execute(sa.text(
        "INSERT INTO missed_dose_deliveries "
        "(id, occurrence_id, patient_id, alert_id, legacy_reminder_log_id, channel, status, "
        "attempts, max_attempts, next_attempt_at, lease_until, claim_token, failure_code, "
        "provider_metadata, accepted_at, acknowledged_at, created_at, updated_at) "
        "SELECT id, occurrence_id, elder_id, alert_log_id, reminder_log_id, 'telegram', status, "
        "attempts, max_attempts, next_attempt_at, lease_until, NULL, failure_code, "
        "NULL, accepted_at, acknowledged_at, created_at, created_at "
        "FROM missed_dose_deliveries_f12_old"
    ))
    bind.execute(sa.text(
        "INSERT INTO missed_dose_delivery_attempts "
        "(id, delivery_id, attempt_number, started_at, finished_at, outcome, failure_code) "
        "SELECT id, delivery_id, attempt_number, started_at, finished_at, outcome, failure_code "
        "FROM missed_dose_delivery_attempts_f12_old"
    ))
    op.drop_table("missed_dose_delivery_attempts_f12_old")
    op.drop_table("missed_dose_deliveries_f12_old")


def downgrade():
    raise RuntimeError("Downgrade would discard delivery provenance; restore a verified backup")
