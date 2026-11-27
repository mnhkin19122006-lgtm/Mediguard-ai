from typing import Optional, List
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, UploadFile, File, Query
import logging
from sqlalchemy.orm import Session
from datetime import datetime, date, timedelta
from pathlib import Path
import shutil
import uuid

from app.database import get_db
from app.config import REF_IMAGES_DIR
from app.models.schedule import Schedule
from app.models.medication import Medication
from app.models.user import User, Role
from app.models.interaction_log import InteractionLog
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from app.models.delivery import ReminderDelivery, DeliveryStatus
from app.schemas.schedule import ScheduleCreate, ScheduleResponse, ScheduleUpdate, ElderRespondRequest
from app.voice.tts_service import (
    generate_reminder_speech,
    generate_confirmation_speech,
    generate_unsure_speech,
    generate_help_speech
)
from app.core.notifier import send_telegram_alert
from app.core.zalo_service import zalo_service
from app.api.websocket import broadcast_sync
from app.core.security import get_current_user, require_elder_access
from app.services.occurrence_service import ensure_rolling_occurrences, synchronize_occurrences_for_schedule_change
from app.services.medication_time import patient_zone, patient_today, local_day_bounds_utc
from app.core.occurrence_lock import begin_occurrence_write
from sqlalchemy.exc import OperationalError, SQLAlchemyError

router = APIRouter(prefix="/api/schedules", tags=["Schedules"])
logger = logging.getLogger(__name__)


async def _send_alert_after_response(message: str) -> None:
    try:
        await send_telegram_alert(message)
    except Exception as exc:
        logger.error("Không thể gửi cảnh báo Telegram: %s", type(exc).__name__)

@router.get("/")
def get_schedules_with_status(
    elder_id: Optional[int] = Query(None, description="ID người cao tuổi cần lấy lịch"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Lấy danh sách các cữ thuốc cùng với các loại thuốc và trạng thái sự kiện hôm nay.
    Bảo vệ RBAC/IDOR:
    - ELDER chỉ xem lịch của chính mình.
    - CAREGIVER chỉ xem lịch của người cao tuổi được liên kết.
    - ADMIN xem được toàn bộ hoặc theo elder_id.
    """
    query = db.query(Schedule).filter(Schedule.is_active == True)

    if current_user.role == Role.ELDER:
        if elder_id is not None and elder_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Không có quyền truy cập dữ liệu của người cao tuổi này"
            )
        query = query.filter(Schedule.elder_id == current_user.id)
    elif current_user.role == Role.CAREGIVER:
        if elder_id is not None:
            require_elder_access(elder_id, current_user)
            query = query.filter(Schedule.elder_id == elder_id)
        else:
            assigned_ids = [e.id for e in current_user.assigned_elders]
            query = query.filter(Schedule.elder_id.in_(assigned_ids))
    elif current_user.role == Role.ADMIN:
        if elder_id is not None:
            query = query.filter(Schedule.elder_id == elder_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vai trò không có quyền truy cập lịch uống thuốc"
        )

    schedules = query.all()
    result = []

    for sch in schedules:
        # Lấy danh sách thuốc của cữ này
        meds = db.query(Medication).filter(
            Medication.elder_id == sch.elder_id,
            Medication.time_period == sch.time_period,
            Medication.is_active == True
        ).all()

        # Kiểm tra các sự kiện độc lập trong ngày hôm nay
        elder = db.query(User).filter_by(id=sch.elder_id).first()
        try:
            start_of_day, end_of_day = local_day_bounds_utc(patient_today(elder), patient_zone(elder))
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail="Cần xác minh múi giờ của người cao tuổi trước khi xem trạng thái lịch thuốc trong ngày",
            ) from exc
        logs = db.query(InteractionLog).filter(
            InteractionLog.schedule_id == sch.id,
            InteractionLog.timestamp >= start_of_day,
            InteractionLog.timestamp < end_of_day,
        ).all()

        # Only the explicit HEARD action is an intake ACK. UNSURE/HELP and
        # historical conversation logs are not proof that medication was taken.
        user_responded = any(
            l.event_type == "user_responded" and
            (l.device_action == "USER_INTAKE_CONFIRM" or l.response_content == "Đã nghe nhắc và uống thuốc")
            for l in logs
        )
        device_recorded = any(l.event_type == "device_recorded" for l in logs)
        caregiver_confirmed = any(l.event_type == "caregiver_confirmed" for l in logs)

        # Lấy CV status gần nhất nếu có
        cv_logs = [l for l in logs if l.cv_status and l.cv_status != "NONE"]
        latest_cv_status = cv_logs[-1].cv_status if cv_logs else "NONE"

        result.append({
            "id": sch.id,
            "elder_id": sch.elder_id,
            "time_period": sch.time_period,
            "target_time": sch.target_time,
            "verified_by": sch.verified_by,
            "verified_at": sch.verified_at,
            "notes": sch.notes,
            "reference_image": sch.reference_image,
            "compartment_number": sch.compartment_number or (1 if sch.time_period == "Sáng" else 2),
            "medications": [
                {"id": m.id, "name": m.name, "dosage": m.dosage, "instruction": m.instruction, "reference_image": m.reference_image}
                for m in meds
            ],
            # 3 TRẠNG THÁI TÁCH BẠCH ĐỘC LẬP
            "status": {
                "user_responded": user_responded,
                "device_recorded": device_recorded,
                "caregiver_confirmed": caregiver_confirmed,
                "cv_status": latest_cv_status
            }
        })

    return result

@router.post("/{schedule_id}/upload-reference-image")
async def upload_schedule_reference_image(
    schedule_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Quy định con cái/người chăm sóc là người chụp ảnh mẫu & chia thuốc:
    Con cái chụp ảnh mẫu ngăn thuốc sau khi chia vào khay/hộp để làm chuẩn đối chiếu.
    """
    sch = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Không tìm thấy cữ thuốc")

    require_elder_access(sch.elder_id, current_user)

    if current_user.role == Role.ELDER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ người chăm sóc mới được chụp và cập nhật ảnh mẫu ngăn thuốc"
        )

    ext = (Path(file.filename or "").suffix or ".jpg").lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        raise HTTPException(status_code=400, detail="Định dạng tệp hình ảnh không được hỗ trợ")

    filename = f"ref_comp_{schedule_id}_{uuid.uuid4().hex[:8]}{ext}"
    dest_path = (REF_IMAGES_DIR / filename).resolve()

    if REF_IMAGES_DIR.resolve() not in dest_path.parents:
        raise HTTPException(status_code=400, detail="Đường dẫn lưu tệp không hợp lệ")

    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    sch.reference_image = filename
    db.commit()

    broadcast_sync("schedule_updated", {
        "schedule_id": sch.id,
        "action": "reference_image_updated",
        "reference_image": filename
    })

    return {
        "success": True,
        "schedule_id": sch.id,
        "reference_image": filename,
        "reference_image_url": f"/storage/reference_images/{filename}"
    }

@router.post("/", response_model=ScheduleResponse)
def create_schedule(
    sch_in: ScheduleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Tạo lịch dùng thuốc mới. BẮT BUỘC phải có người chăm sóc/quản trị viên xác minh.
    Chống IDOR & cấm người cao tuổi tự tạo/xác minh lịch.
    """
    if current_user.role == Role.ELDER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Người cao tuổi không có quyền tự tạo hoặc xác minh lịch uống thuốc. Bắt buộc người chăm sóc hoặc nhân viên y tế thực hiện."
        )

    require_elder_access(sch_in.elder_id, current_user)

    if not sch_in.verified_by:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Lịch dùng thuốc bắt buộc phải có verified_by (ID người chăm sóc chịu trách nhiệm xác minh)"
        )

    if sch_in.verified_by == sch_in.elder_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Người cao tuổi không thể tự xác minh lịch uống thuốc. Bắt buộc người chăm sóc hoặc nhân viên y tế xác minh."
        )

    verifier = db.query(User).filter(User.id == sch_in.verified_by).first()
    if not verifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Người xác minh (verified_by) không tồn tại trong hệ thống"
        )

    if verifier.role not in [Role.CAREGIVER, Role.ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Người xác minh phải có vai trò người chăm sóc hoặc quản trị viên"
        )

    if current_user.role == Role.CAREGIVER and sch_in.verified_by != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Người chăm sóc chỉ được xác minh lịch bằng định danh của chính mình"
        )

    db_sch = Schedule(
        elder_id=sch_in.elder_id,
        time_period=sch_in.time_period,
        target_time=sch_in.target_time,
        notes=sch_in.notes,
        verified_by=sch_in.verified_by,
        verified_at=datetime.utcnow(),
        is_active=sch_in.is_active
    )
    elder = db.query(User).filter_by(id=sch_in.elder_id).first()
    try:
        patient_zone(elder)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.add(db_sch)
    db.commit()
    db.refresh(db_sch)

    # [CRITICAL FIX]: Sinh occurrence tự động khi tạo lịch mới
    ensure_rolling_occurrences(db, db_sch.elder_id)

    broadcast_sync("schedule_updated", {"schedule_id": db_sch.id, "action": "created"})
    return db_sch

@router.post("/{schedule_id}/remind")
async def trigger_schedule_reminder(
    schedule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Phát thông báo nhắc nhở cữ thuốc qua giọng đọc tiếng Việt.
    Ghi nhận sự kiện 'reminder_sent' bất biến vào InteractionLog.
    """
    sch = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch")

    require_elder_access(sch.elder_id, current_user)

    meds = db.query(Medication).filter(
        Medication.elder_id == sch.elder_id,
        Medication.time_period == sch.time_period,
        Medication.is_active == True
    ).all()
    med_names = [m.name for m in meds]

    audio_file, speech_text = await generate_reminder_speech("Bác", sch.time_period, med_names)

    # Ghi nhận sự kiện reminder_sent
    log_entry = InteractionLog(
        schedule_id=sch.id,
        elder_id=sch.elder_id,
        event_type="reminder_sent",
        response_content=speech_text,
        audio_url=f"/storage/audio_cache/{audio_file}" if audio_file else None,
        timestamp=datetime.utcnow()
    )
    db.add(log_entry)
    db.commit()

    broadcast_sync("reminder_sent", {"schedule_id": sch.id, "time_period": sch.time_period})

    return {
        "success": True,
        "event_type": "reminder_sent",
        "speech_text": speech_text,
        "audio_url": f"/storage/audio_cache/{audio_file}" if audio_file else None,
        "medications": med_names
    }

@router.post("/{schedule_id}/respond")
async def elder_respond(
    schedule_id: int,
    req: ElderRespondRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Người cao tuổi tương tác qua 3 nút bấm hoặc giọng nói:
    - HEARD: Đã nghe nhắc / Đã uống xong -> Phát âm thanh chuông + đọc to tên từng loại thuốc đã uống!
    - UNSURE: Chưa chắc chắn -> Trấn an, chuyển người nhà kiểm tra.
    - HELP: Cần trợ giúp khẩn cấp -> Gửi Telegram báo động.
    """
    if req.response_type.upper() == "HEARD":
        try:
            begin_occurrence_write(db)
        except SQLAlchemyError:
            db.rollback()
            raise HTTPException(status_code=503, detail="Chưa lưu được xác nhận, vui lòng thử lại")

    sch = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch")

    require_elder_access(sch.elder_id, current_user)

    if not sch.is_active:
        raise HTTPException(status_code=409, detail="Cữ thuốc không còn hoạt động")

    if req.response_type.upper() == "HEARD" and (
        current_user.role != Role.ELDER or current_user.id != sch.elder_id
    ):
        raise HTTPException(status_code=403, detail="Chỉ người cao tuổi sở hữu cữ thuốc được xác nhận đã uống")

    meds = db.query(Medication).filter(
        Medication.elder_id == sch.elder_id,
        Medication.time_period == sch.time_period,
        Medication.is_active == True
    ).all()
    med_names = [m.name for m in meds]

    if req.response_type.upper() == "HEARD":
        # A Schedule recurs daily; its UTC-day log is the current occurrence.
        # Keep the legacy HEARD marker in the lookup for old confirmations.
        elder = db.query(User).filter_by(id=sch.elder_id).first()
        day_start, day_end = local_day_bounds_utc(patient_today(elder), patient_zone(elder))
        prior_ack = db.query(InteractionLog).filter(
            InteractionLog.schedule_id == sch.id,
            InteractionLog.elder_id == sch.elder_id,
            InteractionLog.event_type == "user_responded",
            InteractionLog.timestamp >= day_start,
            InteractionLog.timestamp < day_end,
            InteractionLog.response_content == "Đã nghe nhắc và uống thuốc",
        ).first()
        if prior_ack:
            raise HTTPException(status_code=409, detail="Cữ thuốc hôm nay đã được xác nhận")

        occurrence = db.query(MedicationOccurrence).filter(
            MedicationOccurrence.schedule_id == sch.id,
            MedicationOccurrence.elder_id == sch.elder_id,
            MedicationOccurrence.scheduled_at_utc >= day_start,
            MedicationOccurrence.scheduled_at_utc < day_end,
            MedicationOccurrence.status.in_([OccurrenceStatus.PENDING, OccurrenceStatus.TRIGGERED]),
        ).order_by(MedicationOccurrence.scheduled_at_utc.desc()).with_for_update().first()
        if occurrence:
            occurrence.status = OccurrenceStatus.ACKNOWLEDGED
            occurrence.acknowledged_at = datetime.utcnow()
            from app.services.missed_dose_delivery import acknowledge_occurrence
            acknowledge_occurrence(db, occurrence.id)
            delivery = db.query(ReminderDelivery).filter_by(occurrence_id=occurrence.id).first()
            if delivery and delivery.status in (DeliveryStatus.PENDING, DeliveryStatus.SENDING):
                delivery.status = DeliveryStatus.SUPERSEDED

        # Store the ACK while holding the short SQLite write transaction.
        log1 = InteractionLog(
            schedule_id=sch.id,
            elder_id=sch.elder_id,
            event_type="user_responded",
            response_content="Đã nghe nhắc và uống thuốc",
            device_action="USER_INTAKE_CONFIRM",
            audio_url=None,
            notes=f"Đã ghi nhận các thuốc: {', '.join(med_names)}",
            timestamp=datetime.utcnow()
        )
        db.add(log1)
        pending_alerts = db.query(InteractionLog).filter(
            InteractionLog.schedule_id == sch.id,
            InteractionLog.event_type == "alert",
            InteractionLog.device_action == "UNRESPONSIVE_ALERT",
            InteractionLog.timestamp >= day_start,
        ).all()
        for pending in pending_alerts:
            delivery_event = db.query(InteractionLog).filter(
                InteractionLog.schedule_id == sch.id,
                InteractionLog.response_content == str(pending.id),
                InteractionLog.event_type.in_(["alert_sending", "alert_delivered", "alert_superseded"]),
            ).first()
            if delivery_event is None:
                db.add(InteractionLog(
                    schedule_id=sch.id, elder_id=sch.elder_id,
                    event_type="alert_superseded", response_content=str(pending.id),
                    notes="ACK committed before pending alert delivery",
                    timestamp=datetime.utcnow(),
                ))
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            raise HTTPException(status_code=503, detail="Chưa lưu được xác nhận, vui lòng thử lại")

        # Audio and notifications run after commit, outside the database lock.
        audio_file, speech_text = await generate_confirmation_speech("Bác", sch.time_period, med_names)

        broadcast_sync("elder_responded", {
            "schedule_id": sch.id,
            "response_type": "HEARD",
            "time_period": sch.time_period,
            "medications": med_names,
            "timestamp": datetime.utcnow().isoformat()
        })

        # TỰ ĐỘNG GỬI BÁO CÁO THẲNG QUA TIN NHẮN ZALO CHO CON CÁI
        elder_user = db.query(User).filter(User.id == sch.elder_id).first()
        elder_name = elder_user.full_name if elder_user else "Bác Nguyễn Văn Ba (72 tuổi)"

        ref_img_url = f"/storage/reference_images/{sch.reference_image}" if sch.reference_image else None
        if not ref_img_url and meds:
            for m in meds:
                if m.reference_image:
                    ref_img_url = f"/storage/reference_images/{m.reference_image}"
                    break

        try:
            await zalo_service.send_pill_report(
                elder_name=elder_name,
                elder_id=sch.elder_id,
                schedule_id=sch.id,
                time_period=sch.time_period,
                target_time=sch.target_time,
                medications=med_names,
                captured_image_url=None,
                reference_image_url=ref_img_url,
                cv_status="UNVERIFIED",
                confidence_score=0,
                elder_speech=req.speech_text or "",
                notes=f"Người cao tuổi đã xác nhận cữ thuốc trong MediGuard. Cữ {sch.time_period} ({', '.join(med_names)}); chưa có kết quả đối chiếu ảnh."
            )
        except Exception:
            pass

        return {
            "success": True,
            "status": "HEARD_CONFIRMED",
            "message": "Đã ghi nhận cữ uống thuốc",
            "medications": med_names,
            "speech_text": speech_text,
            "audio_url": f"/storage/audio_cache/{audio_file}" if audio_file else None
        }

    elif req.response_type.upper() == "UNSURE":
        audio_file, speech_text = await generate_unsure_speech("Bác")
        log = InteractionLog(
            schedule_id=sch.id,
            elder_id=sch.elder_id,
            event_type="user_responded",
            response_content="Chưa chắc chắn về thuốc",
            notes="Người già báo chưa chắc chắn, cần người nhà hỗ trợ kiểm tra",
            timestamp=datetime.utcnow()
        )
        db.add(log)
        db.commit()

        broadcast_sync("elder_responded", {
            "schedule_id": sch.id,
            "response_type": "UNSURE",
            "time_period": sch.time_period,
            "timestamp": datetime.utcnow().isoformat()
        })

        # Báo Telegram cho người nhà
        background_tasks.add_task(_send_alert_after_response,
            f"ℹ️ <b>BÁC BÁO CHƯA CHẮC CHẮN VỀ THUỐC</b>\n"
            f"Cữ thuốc: {sch.time_period} ({sch.target_time})\n"
            f"Đề nghị người chăm sóc kiểm tra lại khay thuốc giúp bác."
        )

        return {
            "success": True,
            "status": "UNSURE_REPORTED",
            "speech_text": speech_text,
            "audio_url": f"/storage/audio_cache/{audio_file}" if audio_file else None
        }

    else: # HELP
        audio_file, speech_text = await generate_help_speech("Bác")
        log = InteractionLog(
            schedule_id=sch.id,
            elder_id=sch.elder_id,
            event_type="alert",
            response_content="Yêu cầu trợ giúp khẩn cấp",
            notes="Người cao tuổi bấm nút CẦN GIÚP ĐỠ",
            timestamp=datetime.utcnow()
        )
        db.add(log)
        db.commit()

        broadcast_sync("emergency_alert", {
            "schedule_id": sch.id,
            "response_type": "HELP",
            "time_period": sch.time_period,
            "timestamp": datetime.utcnow().isoformat()
        })

        # Báo động đỏ Telegram
        background_tasks.add_task(_send_alert_after_response,
            f"🚨 <b>KHẨN CẤP: BÁC YÊU CẦU TRỢ GIÚP TỪ MÀN HÌNH KIOSK!</b>\n"
            f"Thời điểm: {datetime.now().strftime('%H:%M:%S')}\n"
            f"Gia đình hãy gọi điện cho bác ngay lập tức!"
        )

        return {
            "success": True,
            "status": "HELP_TRIGGERED",
            "speech_text": speech_text,
            "audio_url": f"/storage/audio_cache/{audio_file}" if audio_file else None
        }


@router.put("/{schedule_id}")
def update_schedule(
    schedule_id: int,
    sch_update: ScheduleUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Cập nhật khung giờ hoặc thông tin lịch uống thuốc.
    Chỉ Người chăm sóc hoặc Quản trị viên mới có quyền cập nhật.
    """
    if current_user.role == Role.ELDER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Người cao tuổi không có quyền chỉnh sửa lịch uống thuốc."
        )

    sch = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch nhắc thuốc")

    require_elder_access(sch.elder_id, current_user)

    old_period = sch.time_period
    # 1. Nếu thay đổi time_period (Sáng/Trưa/Tối), kiểm tra trùng với lịch khác cùng elder
    if sch_update.time_period and sch_update.time_period.strip().capitalize() != sch.time_period:
        new_period = sch_update.time_period.strip().capitalize()
        conflict = db.query(Schedule).filter(
            Schedule.elder_id == sch.elder_id,
            Schedule.time_period == new_period,
            Schedule.is_active == True,
            Schedule.id != sch.id
        ).first()
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Đã tồn tại lịch nhắc cho buổi '{new_period}' của người thân này"
            )
        sch.time_period = new_period
        # Cập nhật time_period cho các thuốc thuộc cữ cũ sang cữ mới
        db.query(Medication).filter(
            Medication.elder_id == sch.elder_id,
            Medication.time_period == old_period,
            Medication.is_active == True
        ).update({"time_period": new_period})

    if sch_update.target_time:
        sch.target_time = sch_update.target_time
    if sch_update.notes is not None:
        sch.notes = sch_update.notes
    if sch_update.compartment_number is not None:
        sch.compartment_number = sch_update.compartment_number
    if sch_update.is_active is not None:
        sch.is_active = sch_update.is_active

    sch.verified_by = current_user.id
    sch.verified_at = datetime.utcnow()

    # Đồng bộ occurrences
    synchronize_occurrences_for_schedule_change(db, sch.id)
    ensure_rolling_occurrences(db, sch.elder_id)

    db.commit()
    db.refresh(sch)

    broadcast_sync("schedule_updated", {
        "schedule_id": sch.id,
        "action": "updated",
        "time_period": sch.time_period,
        "target_time": sch.target_time
    })

    return {
        "success": True,
        "id": sch.id,
        "elder_id": sch.elder_id,
        "time_period": sch.time_period,
        "target_time": sch.target_time,
        "notes": sch.notes,
        "compartment_number": sch.compartment_number,
        "is_active": sch.is_active
    }


@router.delete("/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Xóa lịch uống thuốc (vô hiệu hóa an toàn và hủy các lượt nhắc tương lai).
    """
    if current_user.role == Role.ELDER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Người cao tuổi không có quyền xóa lịch uống thuốc."
        )

    sch = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch nhắc thuốc")

    require_elder_access(sch.elder_id, current_user)

    # 1. Hủy các lượt occurrence tương lai
    sch.is_active = False
    synchronize_occurrences_for_schedule_change(db, sch.id)

    # 2. Đổi time_period để tránh xung đột UniqueConstraint nếu sau này tạo lại cùng buổi
    ts = int(datetime.utcnow().timestamp())
    sch.time_period = f"{sch.time_period}_deleted_{ts}"

    db.commit()

    broadcast_sync("schedule_updated", {
        "schedule_id": schedule_id,
        "action": "deleted"
    })

    return {"success": True, "message": "Đã xóa lịch nhắc thuốc thành công"}
