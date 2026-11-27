
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum, UniqueConstraint, Index, Boolean
from sqlalchemy.orm import relationship
from app.database import Base
import enum
from datetime import datetime

class OccurrenceStatus(enum.Enum):
    PENDING = "PENDING"           # Chờ đến giờ
    TRIGGERED = "TRIGGERED"       # Đã phát tín hiệu gọi/nhắc
    ACKNOWLEDGED = "ACKNOWLEDGED" # Đã được người dùng xác nhận uống
    MISSED = "MISSED"             # Đã quá hạn mà không có phản hồi
    SUPERSEDED = "SUPERSEDED"     # Bị thay thế/hủy bỏ do thay đổi lịch

class MedicationOccurrence(Base):
    __tablename__ = "medication_occurrences"

    id = Column(Integer, primary_key=True, index=True)
    schedule_id = Column(Integer, ForeignKey("schedules.id"), nullable=False, index=True)
    elder_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # Thời điểm dự kiến (ví dụ: 2026-10-28 08:00:00 UTC)
    scheduled_at_utc = Column(DateTime, nullable=False, index=True)
    # Pre-e13 rows have unknown provenance and remain quarantined until reviewed.
    timezone_verified = Column(Boolean, nullable=False, default=True)

    # Thời điểm thực tế xử lý
    triggered_at = Column(DateTime, nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)

    status = Column(Enum(OccurrenceStatus), default=OccurrenceStatus.PENDING, nullable=False)

    # Metadata để debug và audit
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Ràng buộc: Một cữ thuốc trong một lịch chỉ có một occurrence tại một thời điểm chính xác
    __table_args__ = (
        UniqueConstraint('schedule_id', 'scheduled_at_utc', name='_schedule_time_uc'),
        # F10: tra cứu occurrence theo lịch + thời gian + trạng thái (elder_respond)
        Index("ix_occurrence_schedule_time_status", "schedule_id", "scheduled_at_utc", "status"),
    )

    schedule = relationship("Schedule", back_populates="occurrences")
    elder = relationship("User", back_populates="medication_occurrences")
    delivery = relationship("ReminderDelivery", back_populates="occurrence", uselist=False, cascade="all, delete-orphan")
