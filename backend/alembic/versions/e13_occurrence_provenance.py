"""Quarantine legacy occurrence instants until their local date is reviewed.

Revision ID: e13_occurrence_provenance
Revises: e12_patient_timezone
"""
from alembic import op
import sqlalchemy as sa

revision = "e13_occurrence_provenance"
down_revision = "e12_patient_timezone"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_context().as_sql or "timezone_verified" not in {
        c["name"] for c in sa.inspect(op.get_bind()).get_columns("medication_occurrences")
    }:
        # Existing rows are deliberately unverified; fresh ORM rows use True.
        op.add_column("medication_occurrences", sa.Column(
            "timezone_verified", sa.Boolean(), nullable=False, server_default=sa.false()
        ))


def downgrade():
    op.drop_column("medication_occurrences", "timezone_verified")
