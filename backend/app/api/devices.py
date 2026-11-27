import secrets
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from typing import Optional, Literal
from sqlalchemy.orm import Session
from datetime import datetime
from app.database import get_db
from app.models.device_event import DeviceEvent
from app.models.interaction_log import InteractionLog
from app.models.device_credential import DeviceCredential
from app.models.schedule import Schedule
from app.models.user import User, Role
from app.core.security import require_caregiver_or_admin, require_elder_access, get_password_hash, verify_password

router = APIRouter(prefix="/api/devices", tags=["Devices"])

class DeviceEventPayload(BaseModel):
    device_id: str = Field(min_length=1, max_length=128)
    elder_id: int
    schedule_id: Optional[int] = None
    event_name: Literal["COMPARTMENT_OPENED", "BUTTON_PRESSED", "WEIGHT_CHANGED"]
    compartment_index: Optional[int] = Field(None, ge=1)
    raw_payload: Optional[str] = Field(None, max_length=8192)


class DeviceRegistration(BaseModel):
    device_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    elder_id: int


@router.post("/register")
def register_device(payload: DeviceRegistration, db: Session = Depends(get_db),
                    current_user: User = Depends(require_caregiver_or_admin)):
    require_elder_access(payload.elder_id, current_user)
    elder = db.get(User, payload.elder_id)
    if not elder or elder.role != Role.ELDER or not elder.is_active:
        raise HTTPException(404, "Không tìm thấy người cao tuổi")
    if db.get(DeviceCredential, payload.device_id):
        raise HTTPException(409, "Thiết bị đã được đăng ký")
    token = secrets.token_urlsafe(32)
    db.add(DeviceCredential(device_id=payload.device_id, elder_id=payload.elder_id,
                            token_hash=get_password_hash(token)))
    db.commit()
    return {"device_id": payload.device_id, "device_token": token}

@router.post("/event")
def receive_device_event(payload: DeviceEventPayload, db: Session = Depends(get_db),
                         device_token: Optional[str] = Header(None, alias="X-Device-Token")):
    """
    Tiếp nhận sự kiện từ hộp thuốc thông minh ESP32 (MVP 3).
    Ghi nhận DeviceEvent và InteractionLog (device_recorded).
    """
    credential = db.get(DeviceCredential, payload.device_id)
    if not device_token or not credential or not credential.is_active or not verify_password(device_token, credential.token_hash):
        raise HTTPException(401, "Thiết bị chưa được xác thực")
    if credential.elder_id != payload.elder_id:
        raise HTTPException(403, "Thiết bị không thuộc người cao tuổi này")
    elder = db.get(User, payload.elder_id)
    if not elder or not elder.is_active:
        raise HTTPException(403, "Hồ sơ người cao tuổi không hoạt động")
    if payload.schedule_id is not None:
        schedule = db.get(Schedule, payload.schedule_id)
        if not schedule or schedule.elder_id != payload.elder_id:
            raise HTTPException(403, "Lịch thuốc không thuộc người cao tuổi này")
    dev_event = DeviceEvent(
        device_id=payload.device_id,
        elder_id=payload.elder_id,
        event_name=payload.event_name,
        compartment_index=payload.compartment_index,
        raw_payload=payload.raw_payload,
        created_at=datetime.utcnow()
    )
    db.add(dev_event)

    # Ghi nhận sự kiện thiết bị vào nhật ký kiểm toán
    log = InteractionLog(
        schedule_id=payload.schedule_id,
        elder_id=payload.elder_id,
        event_type="device_recorded",
        device_action=f"IOT_{payload.event_name}",
        notes=f"Hộp thuốc {payload.device_id} ghi nhận sự kiện mở ngăn số {payload.compartment_index}",
        timestamp=datetime.utcnow()
    )
    db.add(log)
    db.commit()

    return {"success": True, "message": "Đã tiếp nhận sự kiện thiết bị IoT"}
