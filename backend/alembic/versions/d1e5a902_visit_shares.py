"""Add short-lived visit summary shares.

Revision ID: d1e5a902
Revises: c09d04f02
"""

from alembic import op
import sqlalchemy as sa

revision = "d1e5a902"
down_revision = "c09d04f02"
branch_labels = None
depends_on = None


def upgrade():
    offline = op.get_context().as_sql
    inspector = None if offline else sa.inspect(op.get_bind())
    if offline or not inspector.has_table("visit_shares"):
        op.create_table(
            "visit_shares",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("elder_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("snapshot", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
        )
        if not offline:
            inspector = sa.inspect(op.get_bind())
    indexes = set() if offline else {index["name"] for index in inspector.get_indexes("visit_shares")}
    if "ix_visit_shares_elder_id" not in indexes:
        op.create_index("ix_visit_shares_elder_id", "visit_shares", ["elder_id"])
    if "ix_visit_shares_token_hash" not in indexes:
        op.create_index("ix_visit_shares_token_hash", "visit_shares", ["token_hash"], unique=True)


def downgrade():
    op.drop_index("ix_visit_shares_token_hash", table_name="visit_shares")
    op.drop_index("ix_visit_shares_elder_id", table_name="visit_shares")
    op.drop_table("visit_shares")
