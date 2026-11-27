"""Add nullable IANA patient timezone without shifting historical occurrences.

Revision ID: e12_patient_timezone
Revises: e11_emergency_deliveries
"""
from alembic import op
import sqlalchemy as sa

revision = "e12_patient_timezone"
down_revision = "e11_emergency_deliveries"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_context().as_sql or "timezone" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}:
        op.add_column("users", sa.Column("timezone", sa.String(64), nullable=True))


def downgrade():
    op.drop_column("users", "timezone")
