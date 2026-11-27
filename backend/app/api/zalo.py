from fastapi import APIRouter, Depends, HTTPException, Query, Body
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.core.security import get_current_user, require_caregiver_or_admin, require_elder_access

from app.core.zalo_service import zalo_service, integration_config

router = APIRouter(prefix="/api/zalo", tags=["Zalo OA & Mini App"])


class SendZaloReportRequest(BaseModel):
    elder_name: str = Field(default="Bác Nguyễn Văn Ba (72 tuổi)")
    elder_id: int
    schedule_id: Optional[int] = Field(default=None)
    time_period: str = Field(default="Sáng")
    target_time: str = Field(default="07:30")
    medications: List[str] = Field(default_factory=list)
    captured_image_url: Optional[str] = None
    reference_image_url: Optional[str] = None
    cv_status: str = Field(default="UNVERIFIED")
    confidence_score: float = Field(default=0.0, ge=0, le=1)
    elder_speech: Optional[str] = None
    notes: Optional[str] = None
    recipient_phone: Optional[str] = None
    recipient_name: Optional[str] = None


@router.get("/messages")
def get_zalo_messages(elder_id: Optional[int] = Query(None), limit: int = Query(50, ge=1, le=100), current_user: User = Depends(get_current_user)):
    """
    Lấy danh sách tin nhắn Zalo OA gửi đến con cái kèm ảnh chụp ngăn thuốc.
    """
    if elder_id is not None:
        require_elder_access(elder_id, current_user)
    allowed_ids = None
    if current_user.role == Role.ELDER:
        allowed_ids = {current_user.id}
    elif current_user.role != Role.ADMIN:
        allowed_ids = {elder.id for elder in current_user.assigned_elders}
    return zalo_service.get_messages(elder_id=elder_id, limit=limit, allowed_elder_ids=allowed_ids)


@router.post("/send-report")
async def send_zalo_report(req: SendZaloReportRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Gửi báo cáo cữ thuốc và ảnh chụp ngăn thuốc thẳng qua tin nhắn Zalo của con cái.
    Được gọi tự động khi camera trên giá đỡ chụp và phân tích thành công.
    """
    require_elder_access(req.elder_id, current_user)
    elder = db.query(User).filter(User.id == req.elder_id, User.role == Role.ELDER, User.is_active.is_(True)).first()
    if elder is None:
        raise HTTPException(404, "Không tìm thấy người cao tuổi")
    if req.schedule_id is not None:
        schedule = db.query(Schedule).filter(Schedule.id == req.schedule_id).first()
        if schedule is None:
            raise HTTPException(404, "Không tìm thấy lịch thuốc")
        if schedule.elder_id != req.elder_id:
            raise HTTPException(403, "Lịch thuốc không thuộc người cao tuổi này")
    msg = await zalo_service.send_pill_report(
        elder_name=elder.full_name,
        elder_id=req.elder_id,
        schedule_id=req.schedule_id,
        time_period=req.time_period,
        target_time=req.target_time,
        medications=req.medications,
        captured_image_url=req.captured_image_url,
        reference_image_url=req.reference_image_url,
        cv_status=req.cv_status,
        confidence_score=req.confidence_score,
        elder_speech=req.elder_speech,
        notes=req.notes,
        recipient_phone=req.recipient_phone,
        recipient_name=req.recipient_name,
    )
    if msg.get("status") != "SENT":
        return JSONResponse(status_code=msg.get("http_status", 502), content={
            "success": False,
            "detail": msg.get("error_detail", "Chưa xác nhận gửi Zalo thành công."),
            "message": msg,
        })
    return {"success": True, "message": msg}


@router.post("/confirm-message/{message_id}")
async def confirm_zalo_message(message_id: str, caregiver_name: str = Body("Nguyễn Văn Nam", embed=True), current_user: User = Depends(require_caregiver_or_admin)):
    """
    Xử lý nút bấm 'Xác nhận an tâm' của con cái ngay trên giao diện tin nhắn Zalo OA.
    """
    message = zalo_service.get_message(message_id)
    if message is None:
        raise HTTPException(404, "Không tìm thấy tin nhắn Zalo tương ứng")
    if message.get("elder_id") is None:
        raise HTTPException(403, "Tin nhắn chưa có thông tin chủ sở hữu")
    require_elder_access(message["elder_id"], current_user)
    success = await zalo_service.confirm_message(message_id, caregiver_name=current_user.full_name)
    if not success:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn Zalo tương ứng")
    return {"success": True, "message_id": message_id}


@router.get("/config")
def get_zalo_config():
    """
    Trả về cấu hình Zalo Mini App và Zalo Official Account ở giai đoạn MVP.
    """
    return integration_config()


@router.post("/webhook")
async def zalo_webhook(payload: Dict[str, Any] = Body(...)):
    """
    Tiếp nhận Webhook từ Zalo OA khi người dùng nhắn tin hoặc bấm nút tương tác trên Zalo.
    """
    raise HTTPException(503, "Webhook Zalo chưa được tích hợp; chưa xử lý sự kiện.")
