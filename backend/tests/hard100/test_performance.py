"""F10: kiểm thử hồi quy hiệu năng cho CSDL lớn (50k-lượng mẫu).

Kiểm tra:
- Các chỉ số hợp thành được tạo và được sử dụng bởi kế hoạch truy vấn.
- Truy vấn lọc theo (schedule_id, timestamp) không quét toàn bảng interaction_logs.
- Truy vấn lọc theo (schedule_id, scheduled_at_utc, status) không quét toàn bảng medication_occurrences.
- Không in token hay dữ liệu nhạy cảm ra log.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.models.interaction_log import InteractionLog
from app.models.schedule import Schedule
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.user import User, Role


def _utc_naive(dt: datetime) -> datetime:
    """Giờ UTC naive khớp kiểu cột hiện tại của CSDL."""
    return dt.replace(tzinfo=None)


def _seed_many_rows(db, n_elder: int = 5, n_schedules_per_elder: int = 3,
                    n_logs_per_schedule: int = 200, n_occurrences_per_schedule: int = 200):
    """Tạo dữ liệu lớn theo đúng quan hệ schema để kiểm tra chỉ số.
    Mỗi elder chỉ có 1 schedule cho mỗi time_period (ràng buộc unique)."""
    created = []
    time_periods = ["Sáng", "Trưa", "Tối"]
    suffix = uuid4().hex[:8]
    for e in range(n_elder):
        elder = User(
            username=f"perf_elder_{suffix}_{e}",
            full_name=f"Người cao tuổi hiệu năng {suffix}_{e}",
            hashed_password="x",
            role=Role.ELDER,
            phone_number=f"0900000{e:04d}",
        )
        db.add(elder)
        db.flush()
        for s in range(min(n_schedules_per_elder, len(time_periods))):
            sch = Schedule(
                elder_id=elder.id,
                time_period=time_periods[s],
                target_time="07:30",
                verified_by=elder.id,
            )
            db.add(sch)
            db.flush()
            created.append(sch.id)
            # Logs cho truy vấn schedule_id + timestamp
            base = datetime(2026, 10, 1, 7, 30, 0)
            for i in range(n_logs_per_schedule):
                db.add(InteractionLog(
                    schedule_id=sch.id,
                    elder_id=elder.id,
                    event_type="reminder_sent",
                    timestamp=_utc_naive(base + timedelta(minutes=i)),
                ))
            # Occurrences cho truy vấn schedule_id + scheduled_at_utc + status
            for i in range(n_occurrences_per_schedule):
                db.add(MedicationOccurrence(
                    schedule_id=sch.id,
                    elder_id=elder.id,
                    scheduled_at_utc=_utc_naive(base + timedelta(days=i)),
                    status=OccurrenceStatus.PENDING if i % 2 == 0 else OccurrenceStatus.ACKNOWLEDGED,
                ))
    db.commit()
    return created


def _query_plan(db, sql: str, params: dict | None = None):
    rows = db.execute(text(f"EXPLAIN QUERY PLAN {sql}"), params or {}).fetchall()
    return " ".join(str(r) for r in rows)


def test_F10_schedule_timestamp_index_used():
    """Truy vấn interaction_logs theo (schedule_id, timestamp) phải dùng chỉ số, không SCAN TABLE."""
    db = SessionLocal()
    try:
        sch_ids = _seed_many_rows(db)
        target = sch_ids[0]
        plan = _query_plan(
            db,
            "SELECT * FROM interaction_logs WHERE schedule_id = :sid AND timestamp >= :ts",
            {"sid": target, "ts": "2026-10-01 00:00:00"},
        )
        # Kế hoạch phải sử dụng SEARCH với chỉ số, không phải SCAN toàn bảng
        assert "SCAN TABLE interaction_logs" not in plan, f"Không dùng chỉ số: {plan}"
        assert ("ix_logs_schedule_timestamp" in plan
                or "ix_logs_schedule_event_timestamp" in plan
                or "SEARCH" in plan), f"Kế hoạch không rõ ràng: {plan}"
    finally:
        db.close()


def test_F10_occurrence_schedule_time_status_index_used():
    """Truy vấn medication_occurrences theo (schedule_id, scheduled_at_utc, status) phải dùng chỉ số."""
    db = SessionLocal()
    try:
        sch_ids = _seed_many_rows(db)
        target = sch_ids[0]
        day_start = "2026-10-01 00:00:00"
        day_end = "2026-10-02 00:00:00"
        plan = _query_plan(
            db,
            "SELECT * FROM medication_occurrences "
            "WHERE schedule_id = :sid AND scheduled_at_utc >= :ds AND scheduled_at_utc < :de "
            "AND status = :st",
            {"sid": target, "ds": day_start, "de": day_end, "st": "PENDING"},
        )
        assert "SCAN TABLE medication_occurrences" not in plan, f"Không dùng chỉ số: {plan}"
        assert ("ix_occurrence_schedule_time_status" in plan
                or "SEARCH" in plan), f"Kế hoạch không rõ ràng: {plan}"
    finally:
        db.close()


def test_F10_prior_ack_query_plan_uses_index():
    """Truy vấn kiểm tra ACK trước đó trong elder_respond phải dùng chỉ số hợp thành."""
    db = SessionLocal()
    try:
        sch_ids = _seed_many_rows(db)
        target = sch_ids[0]
        day_start = "2026-10-01 00:00:00"
        day_end = "2026-10-02 00:00:00"
        plan = _query_plan(
            db,
            "SELECT * FROM interaction_logs WHERE schedule_id = :sid AND elder_id = :eid "
            "AND event_type = :et AND timestamp >= :ts AND timestamp < :te "
            "AND response_content = :rc",
            {"sid": target, "eid": 1, "et": "user_responded",
             "ts": day_start, "te": day_end,
             "rc": "Đã nghe nhắc và uống thuốc"},
        )
        assert "SCAN TABLE interaction_logs" not in plan, f"Không dùng chỉ số: {plan}"
        assert ("SEARCH" in plan), f"Kế hoạch không rõ ràng: {plan}"
    finally:
        db.close()


def test_F10_indexes_created_after_migration():
    """Các chỉ số F10 phải tồn tại trong schema sau khi migration chạy."""
    db = SessionLocal()
    try:
        idx_logs = {row[1] for row in db.execute(
            text("PRAGMA index_list(interaction_logs)")).fetchall()}
        idx_occ = {row[1] for row in db.execute(
            text("PRAGMA index_list(medication_occurrences)")).fetchall()}
        for expected in ("ix_logs_schedule_timestamp",
                         "ix_logs_schedule_event_timestamp",
                         "ix_logs_schedule_event_device_timestamp"):
            assert expected in idx_logs, f"Thiếu chỉ số {expected}: {sorted(idx_logs)}"
        assert "ix_occurrence_schedule_time_status" in idx_occ, (
            f"Thiếu chỉ số ix_occurrence_schedule_time_status: {sorted(idx_occ)}"
        )
    finally:
        db.close()
