"""Persist emergency provider deliveries and attempts.

Revision ID: e11_emergency_deliveries
Revises: f10_performance_indexes
"""

from alembic import op
import sqlalchemy as sa

revision = "e11_emergency_deliveries"
down_revision = "f10_performance_indexes"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    offline = op.get_context().as_sql
    inspector = None if offline else sa.inspect(bind)
    columns = set() if offline else {column["name"] for column in inspector.get_columns("symptom_logs")}
    if offline or "alert_key" not in columns:
        op.add_column("symptom_logs", sa.Column("alert_key", sa.String(128), nullable=True))
    if offline or "notification_status" not in columns:
        op.add_column("symptom_logs", sa.Column("notification_status", sa.String(32), nullable=False, server_default="UNKNOWN"))
        if not offline:
            # Historical rows have no provider receipt evidence. Preserve caregiver ACKs separately.
            op.execute(sa.text("UPDATE symptom_logs SET notification_status = CASE WHEN caregiver_confirmed IS TRUE THEN 'CAREGIVER_ACKNOWLEDGED' ELSE 'UNKNOWN' END, caregiver_notified = FALSE"))
    indexes = set() if offline else {index["name"] for index in sa.inspect(bind).get_indexes("symptom_logs")}
    constraints = set() if offline else {constraint["name"] for constraint in sa.inspect(bind).get_unique_constraints("symptom_logs")}
    if offline or "uq_symptom_alert_key" not in indexes | constraints:
        op.create_index("uq_symptom_alert_key", "symptom_logs", ["elder_id", "alert_key"], unique=True)
    if offline or not inspector.has_table("emergency_deliveries"):
        op.create_table(
        "emergency_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symptom_id", sa.Integer(), sa.ForeignKey("symptom_logs.id"), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_attempt_at", sa.DateTime()),
        sa.Column("lease_until", sa.DateTime()),
        sa.Column("accepted_at", sa.DateTime()),
        sa.Column("acknowledged_at", sa.DateTime()),
        sa.Column("failure_code", sa.String(64)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("symptom_id", "channel", name="uq_emergency_symptom_channel"),
    )
    if offline or "ix_emergency_deliveries_symptom_id" not in {index["name"] for index in sa.inspect(bind).get_indexes("emergency_deliveries")}:
        op.create_index("ix_emergency_deliveries_symptom_id", "emergency_deliveries", ["symptom_id"])
    if offline or not inspector.has_table("emergency_delivery_attempts"):
        op.create_table(
        "emergency_delivery_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("delivery_id", sa.Integer(), sa.ForeignKey("emergency_deliveries.id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime()),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("failure_code", sa.String(64)),
        sa.UniqueConstraint("delivery_id", "attempt_number", name="uq_emergency_attempt"),
    )
    if offline or "ix_emergency_delivery_attempts_delivery_id" not in {index["name"] for index in sa.inspect(bind).get_indexes("emergency_delivery_attempts")}:
        op.create_index("ix_emergency_delivery_attempts_delivery_id", "emergency_delivery_attempts", ["delivery_id"])


def downgrade():
    op.drop_table("emergency_delivery_attempts")
    op.drop_table("emergency_deliveries")
    op.drop_index("uq_symptom_alert_key", table_name="symptom_logs")
    op.drop_column("symptom_logs", "notification_status")
    op.drop_column("symptom_logs", "alert_key")
