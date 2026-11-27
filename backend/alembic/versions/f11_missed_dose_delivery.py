"""Durable missed dose alert delivery.

Historical alert logs have no occurrence identity or provider proof. They are
left untouched for review; this migration makes no success claims about them.

Revision ID: f11_missed_dose_delivery
Revises: e13_occurrence_provenance
"""
from alembic import op
import sqlalchemy as sa

revision = "f11_missed_dose_delivery"
down_revision = "e13_occurrence_provenance"
branch_labels = None
depends_on = None


def upgrade():
    # The historical initial revision builds current ORM metadata on a fresh
    # database, so these tables may already exist before this revision runs.
    if not op.get_context().as_sql and "missed_dose_deliveries" in sa.inspect(op.get_bind()).get_table_names():
        return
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


def downgrade():
    op.drop_index("ix_missed_dose_delivery_attempts_delivery_id", table_name="missed_dose_delivery_attempts")
    op.drop_table("missed_dose_delivery_attempts")
    op.drop_index("ix_missed_dose_lease", table_name="missed_dose_deliveries")
    op.drop_index("ix_missed_dose_retry", table_name="missed_dose_deliveries")
    op.drop_table("missed_dose_deliveries")
