from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from app.database import Base


class DeviceCredential(Base):
    __tablename__ = "device_credentials"

    device_id = Column(String, primary_key=True)
    elder_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token_hash = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
