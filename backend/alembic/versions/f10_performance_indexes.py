"""F10: chỉ số hiệu năng cho truy vấn 50.000 dòng.

Thêm chỉ số hợp thành cho interaction_logs và medication_occurrences
để các truy vấn trong elder_respond / get_schedules_with_status không
phải quét toàn bảng khi CSDL lớn.

Chế độ offline (alembic --sql): không gọi sa.inspect (MockConnection
không thể inspect), chỉ sinh SQL CREATE INDEX vô điều kiện.
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "f10_performance_indexes"
down_revision = "d1e5a902"
branch_labels = None
depends_on = None

_OFFLINE = None


def _get_inspector():
    global _OFFLINE
    context = op.get_context()
    offline = getattr(context, "as_sql", False)
    _OFFLINE = offline
    if offline:
        return None
    return sa.inspect(op.get_bind())


def _existing_indexes(inspector, table_name):
    if inspector is None:
        return set()
    return {index["name"] for index in inspector.get_indexes(table_name)}


def _create_index_if_missing(inspector, index_name, table_name, columns, **kw):
    existing = _existing_indexes(inspector, table_name)
    if index_name not in existing:
        op.create_index(index_name, table_name, columns, **kw)


def upgrade():
    inspector = _get_inspector()

    # interaction_logs: schedule_id + timestamp (get_schedules_with_status)
    _create_index_if_missing(
        inspector, "ix_logs_schedule_timestamp", "interaction_logs",
        ["schedule_id", "timestamp"],
    )

    # interaction_logs: schedule_id + event_type + timestamp (elder_respond prior_ack)
    _create_index_if_missing(
        inspector, "ix_logs_schedule_event_timestamp", "interaction_logs",
        ["schedule_id", "event_type", "timestamp"],
    )

    # interaction_logs: schedule_id + event_type + device_action + timestamp (pending_alerts)
    _create_index_if_missing(
        inspector, "ix_logs_schedule_event_device_timestamp", "interaction_logs",
        ["schedule_id", "event_type", "device_action", "timestamp"],
    )

    # medication_occurrences: schedule_id + scheduled_at_utc + status (elder_respond occurrence lookup)
    _create_index_if_missing(
        inspector, "ix_occurrence_schedule_time_status", "medication_occurrences",
        ["schedule_id", "scheduled_at_utc", "status"],
    )


def downgrade():
    op.drop_index("ix_occurrence_schedule_time_status", table_name="medication_occurrences")
    op.drop_index("ix_logs_schedule_event_device_timestamp", table_name="interaction_logs")
    op.drop_index("ix_logs_schedule_event_timestamp", table_name="interaction_logs")
    op.drop_index("ix_logs_schedule_timestamp", table_name="interaction_logs")
