from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from datetime import datetime

from app.database import get_db
from app.models.interaction_log import InteractionLog
from app.models.schedule import Schedule
from app.models.missed_dose_delivery import MissedDoseDelivery
from app.models.occurrence import MedicationOccurrence
from app.models.user import User, Role
from app.schemas.log import InteractionLogResponse, CaregiverConfirmRequest
from app.api.websocket import broadcast_sync
from app.core.security import get_current_user, require_elder_access, has_family_pin_scope, security_scheme

router = APIRouter(prefix="/api/logs", tags=["Logs"])


@router.get("/missed-dose-deliveries/review")
def missed_dose_delivery_review(current_user: User = Depends(get_current_user),
                                db: Session = Depends(get_db)):
    if current_user.role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    rows = db.query(MissedDoseDelivery).filter(
        MissedDoseDelivery.status.in_(("FAILED", "UNKNOWN")),
        MissedDoseDelivery.attempts >= MissedDoseDelivery.max_attempts,
    ).order_by(MissedDoseDelivery.updated_at.desc()).limit(200).all()
    return [{"id": row.id, "occurrence_id": row.occurrence_id,
             "patient_id": row.patient_id, "channel": row.channel,
             "status": row.status, "attempts": row.attempts,
             "failure_code": row.failure_code, "updated_at": row.updated_at} for row in rows]


@router.post("/missed-dose-deliveries/{delivery_id}/ack")
def acknowledge_missed_dose_alert(delivery_id: int,
                                  current_user: User = Depends(get_current_user),
                                  db: Session = Depends(get_db)):
    if current_user.role not in (Role.CAREGIVER, Role.ADMIN):
        raise HTTPException(status_code=403, detail="Caregiver access required")
    row = db.query(MissedDoseDelivery).filter_by(id=delivery_id).with_for_update().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Delivery not found")
    require_elder_access(row.patient_id, current_user)
    if row.status != "CAREGIVER_ACKNOWLEDGED":
        row.status = "CAREGIVER_ACKNOWLEDGED"
        row.acknowledged_at = datetime.utcnow()
        row.next_attempt_at = None
        occurrence = db.get(MedicationOccurrence, row.occurrence_id)
        db.add(InteractionLog(schedule_id=occurrence.schedule_id, elder_id=row.patient_id,
                              event_type="caregiver_confirmed", confirmed_by=current_user.id,
                              response_content=str(delivery_id), timestamp=row.acknowledged_at))
        db.commit()
    return {"id": row.id, "status": row.status}

@router.get("/", response_model=List[InteractionLogResponse])
def get_interaction_logs(
    elder_id: Optional[int] = Query(None, description="ID người cao tuổi cần xem nhật ký"),
    limit: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Lấy toàn bộ nhật ký chuỗi sự kiện kiểm toán bất biến (Audit Trail).
    Bảo vệ RBAC/IDOR:
    - ELDER chỉ xem nhật ký của chính mình.
    - CAREGIVER chỉ xem nhật ký của người cao tuổi đã liên kết.
    - ADMIN xem được toàn bộ hoặc theo elder_id.
    """
    query = db.query(InteractionLog)

    if current_user.role == Role.ELDER:
        if elder_id is not None and elder_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Không có quyền truy cập dữ liệu của người cao tuổi này"
            )
        query = query.filter(InteractionLog.elder_id == current_user.id)
    elif current_user.role == Role.CAREGIVER:
        if elder_id is not None:
            require_elder_access(elder_id, current_user)
            query = query.filter(InteractionLog.elder_id == elder_id)
        else:
            assigned_ids = [e.id for e in current_user.assigned_elders]
            query = query.filter(InteractionLog.elder_id.in_(assigned_ids))
    elif current_user.role == Role.ADMIN:
        if elder_id is not None:
            query = query.filter(InteractionLog.elder_id == elder_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vai trò không có quyền xem nhật ký"
        )

    return query.order_by(InteractionLog.timestamp.desc()).limit(limit).all()

@router.post("/{target_id}/caregiver-confirm")
def caregiver_confirm(
    target_id: int,
    req: CaregiverConfirmRequest,
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Người chăm sóc xác nhận: 'Tôi đã kiểm tra & xác nhận an toàn'.
    Ghi nhận sự kiện 'caregiver_confirmed' độc lập vào cơ sở dữ liệu.
    Chống giả mạo caregiver_id và chống IDOR chéo người cao tuổi.
    """
    if current_user.role not in (Role.CAREGIVER, Role.ADMIN) and not has_family_pin_scope(auth, current_user):
        raise HTTPException(status_code=403, detail="Cần quyền người chăm sóc để xác nhận an toàn")


    sch = db.query(Schedule).filter(Schedule.id == target_id).first()
    if sch:
        elder_id = sch.elder_id
        schedule_id = sch.id
    else:
        log_item = db.query(InteractionLog).filter(InteractionLog.id == target_id).first()
        if log_item:
            elder_id = log_item.elder_id
            schedule_id = log_item.schedule_id
        else:
            raise HTTPException(status_code=404, detail="Không tìm thấy lịch hoặc bản ghi nhật ký phù hợp")

    require_elder_access(elder_id, current_user)

    # Đảm bảo confirmed_by luôn là ID người dùng thực tế đang gửi request
    confirmed_by_id = current_user.id

    # Chỉ cảnh báo nếu caregiver_id được gửi lên và nó khác với người đang đăng nhập (trừ ADMIN)
    # Không ném 403 nếu req.caregiver_id bị trống, vì ta sẽ dùng confirmed_by_id từ token
    if req.caregiver_id and req.caregiver_id != current_user.id and current_user.role != Role.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Định danh người chăm sóc ({req.caregiver_id}) không khớp với phiên đăng nhập hiện tại"
        )


    log_entry = InteractionLog(
        schedule_id=schedule_id,
        elder_id=elder_id,
        event_type="caregiver_confirmed",
        confirmed_by=confirmed_by_id,
        notes=req.notes or "Người nhà đã đối chiếu và xác nhận an toàn",
        timestamp=datetime.utcnow()
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)

    broadcast_sync("caregiver_confirmed", {
        "schedule_id": schedule_id,
        "elder_id": elder_id,
        "confirmed_by": confirmed_by_id,
        "notes": log_entry.notes,
        "timestamp": log_entry.timestamp.isoformat()
    })

    return {
        "success": True,
        "event_type": "caregiver_confirmed",
        "message": "Đã ghi nhận người chăm sóc xác nhận thành công",
        "log_id": log_entry.id
    }
