"""Unique keys for explicit daily ACK and alert lifecycle events.

Back up the database and check for duplicate explicit ACK rows before applying
this migration to an existing installation. Legacy unmarked responses are not
rewritten or deleted.
"""

from alembic import op
import sqlalchemy as sa

revision = "c09d04f02"
down_revision = "38b3ce8f473f"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name == "sqlite":
        if not op.get_context().as_sql:
            duplicates = op.get_bind().execute(sa.text("""
                SELECT schedule_id, date(timestamp), count(*) FROM interaction_logs
                WHERE device_action = 'USER_INTAKE_CONFIRM'
                GROUP BY schedule_id, date(timestamp) HAVING count(*) > 1
            """)).first()
            if duplicates:
                raise RuntimeError("Duplicate explicit ACKs require manual review before migration")
        op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_explicit_ack_schedule_day ON interaction_logs (schedule_id, date(timestamp)) WHERE device_action = 'USER_INTAKE_CONFIRM'")
        op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_alert_lifecycle_event ON interaction_logs (event_type, response_content) WHERE event_type IN ('alert_sending', 'alert_delivered', 'alert_superseded')")


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        op.drop_index("uq_alert_lifecycle_event", table_name="interaction_logs")
        op.drop_index("uq_explicit_ack_schedule_day", table_name="interaction_logs")
