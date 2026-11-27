
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database import Base
import enum
from datetime import datetime

class DeliveryStatus(enum.Enum):
    PENDING = "PENDING"       # Chờ gửi
    SENDING = "SENDING"       # Đang trong quá trình gọi WebSocket
    DELIVERED = "DELIVERED"   # Kiosk đã xác nhận nhận lời nhắc (Delivery ACK)
    FAILED = "FAILED"         # Thất bại sau nhiều lần retry
    SUPERCEDED = "SUPERCEDED" # Bị hủy do người dùng đã ACK uống thuốc

class ReminderDelivery(Base):
    __tablename__ = "reminder_deliveries"

    id = Column(Integer, primary_key=True, index=True)
    occurrence_id = Column(Integer, ForeignKey("medication_occurrences.id", ondelete="CASCADE"), nullable=False, index=True)

    # Trạng thái giao hàng
    status = Column(Enum(DeliveryStatus), default=DeliveryStatus.PENDING, nullable=False)

    # Tracking thời gian
    created_at = Column(DateTime, default=datetime.utcnow)
    last_attempt_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)

    # Retry logic
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)

    # Ràng buộc: Mỗi occurrence chỉ có một bản ghi giao hàng duy nhất
    __table_args__ = (
        UniqueConstraint('occurrence_id', name='_uq_occurrence_delivery'),
    )

    occurrence = relationship("MedicationOccurrence", back_populates="delivery")
