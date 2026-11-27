import os
import re
import json
import asyncio
import logging
import httpx
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends, Query, status, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.config import DEFAULT_VIETNAMESE_VOICE, DEFAULT_VOICE_RATE, STORAGE_DIR
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.models.medication import Medication
from app.models.interaction_log import InteractionLog
from app.models.symptom_log import SymptomLog
from app.services.emergency_delivery import enqueue, dispatch_for_symptom
from app.voice.tts_service import text_to_speech, get_cached_tts
from app.core.rule_engine import evaluate_safety_and_intent
from app.core.security import get_current_user, get_current_user_flexible, require_elder_access
from app.api.websocket import broadcast_sync
from app.core.llm_service import (
    get_groq_key,
    get_smart_llm_reply,
    get_realtime_weather_summary,
    detect_search_need,
    get_conversation_history,
    save_conversation_turn,
    clear_conversation_history
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/voice", tags=["Voice"])


@router.post("/transcribe")
async def transcribe_mobile_audio(
    audio: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Transcribe a short mobile recording without retaining the audio."""
    allowed_types = {"audio/webm", "audio/mp4", "audio/x-m4a", "audio/ogg", "audio/wav"}
    media_type = (audio.content_type or "").split(";", 1)[0].lower()
    if media_type not in allowed_types:
        raise HTTPException(415, "Định dạng âm thanh không được hỗ trợ")
    content = await audio.read(10 * 1024 * 1024 + 1)
    await audio.close()
    if not content or len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Bản ghi âm trống hoặc vượt quá 10 MB")
    api_key = get_groq_key()
    if not api_key:
        raise HTTPException(503, "Chưa cấu hình dịch vụ nhận diện giọng nói")
    extension = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/x-m4a": "m4a", "audio/ogg": "ogg", "audio/wav": "wav"}[media_type]
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": "whisper-large-v3-turbo", "language": "vi", "response_format": "json"},
                files={"file": (f"speech.{extension}", content, media_type)},
            )
            response.raise_for_status()
            transcript = response.json().get("text", "").strip()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Mobile transcription failed: %s", type(exc).__name__)
        raise HTTPException(502, "Không thể nhận diện giọng nói lúc này") from exc
    if not transcript:
        raise HTTPException(422, "Không nghe rõ lời nói, vui lòng thử lại")
    return {"text": transcript}

PREFERENCES_FILE = STORAGE_DIR / "companion_preferences.json"
SESSIONS_FILE = STORAGE_DIR / "companion_sessions.json"


def _load_json_data(file_path: Path) -> Dict[str, Any]:
    """Đọc dữ liệu JSON an toàn, không văng lỗi khi file thiếu hoặc hỏng định dạng."""
    if not file_path.exists():
        return {}
    try:
        content = file_path.read_text(encoding="utf-8").strip()
        if not content:
            return {}
        return json.loads(content)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("Không thể đọc file cấu hình %s (%s). Khởi tạo mặc định.", file_path.name, type(e).__name__)
        return {}


def _save_json_data(file_path: Path, data: Dict[str, Any]) -> None:
    """Ghi dữ liệu JSON nguyên tử qua file tạm để chống hỏng dữ liệu khi ghi đồng thời."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = file_path.with_name(f"{file_path.stem}.{os.getpid()}.tmp")
    try:
        tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, file_path)
    except Exception as e:
        tmp_path.unlink(missing_ok=True)
        logger.error("Lỗi khi ghi file dữ liệu %s: %s", file_path.name, type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Lỗi lưu trữ dữ liệu hệ thống"
        )


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    voice: Optional[str] = None
    rate: Optional[str] = None


class VoiceProcessRequest(BaseModel):
    user_speech: str
    voice: Optional[str] = None
    rate: Optional[str] = None
    elder_id: Optional[int] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = Field(default=None, max_length=100)


class CompanionPreferencesPayload(BaseModel):
    elder_id: int
    preferred_voice: Optional[str] = DEFAULT_VIETNAMESE_VOICE
    speech_rate: Optional[str] = DEFAULT_VOICE_RATE
    daily_greeting_enabled: Optional[bool] = True
    reminder_tone: Optional[str] = "gentle"
    favorite_topics: Optional[List[str]] = Field(default_factory=list)
    custom_notes: Optional[str] = None


class CompanionPreferencesResponse(BaseModel):
    success: bool
    elder_id: int
    preferences: Dict[str, Any]


# ==============================================================================
# ENDPOINT BẢO MẬT COMPANION PREFERENCES & SESSIONS
# ==============================================================================

@router.get("/preferences", response_model=CompanionPreferencesResponse)
@router.get("/companion/preferences", response_model=CompanionPreferencesResponse)
def get_companion_preferences(
    elder_id: int = Query(..., description="ID người cao tuổi cần xem sở thích"),
    current_user: User = Depends(get_current_user_flexible),
    db: Session = Depends(get_db)
):
    """
    Lấy thông tin cài đặt sở thích trò chuyện đồng hành của người cao tuổi.
    Bảo vệ phân quyền: Người chăm sóc chỉ được xem người cao tuổi được phân quyền.
    """
    require_elder_access(elder_id, current_user)
    elder = db.query(User).filter(User.id == elder_id, User.role == Role.ELDER).first()
    if not elder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người cao tuổi")

    all_prefs = _load_json_data(PREFERENCES_FILE)
    elder_prefs = all_prefs.get(str(elder_id), {
        "preferred_voice": DEFAULT_VIETNAMESE_VOICE,
        "speech_rate": DEFAULT_VOICE_RATE,
        "daily_greeting_enabled": True,
        "reminder_tone": "gentle",
        "favorite_topics": [],
        "custom_notes": ""
    })
    return {
        "success": True,
        "elder_id": elder_id,
        "preferences": elder_prefs
    }


@router.post("/preferences", response_model=CompanionPreferencesResponse)
@router.post("/companion/preferences", response_model=CompanionPreferencesResponse)
def update_companion_preferences(
    payload: CompanionPreferencesPayload,
    current_user: User = Depends(get_current_user_flexible),
    db: Session = Depends(get_db)
):
    """
    Cập nhật sở thích trò chuyện đồng hành cho người cao tuổi.
    Bảo vệ phân quyền: Người chăm sóc chỉ được cập nhật người cao tuổi được phân quyền.
    """
    elder_id = payload.elder_id
    require_elder_access(elder_id, current_user)
    elder = db.query(User).filter(User.id == elder_id, User.role == Role.ELDER).first()
    if not elder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người cao tuổi")

    all_prefs = _load_json_data(PREFERENCES_FILE)
    updated_dict = {
        "preferred_voice": payload.preferred_voice or DEFAULT_VIETNAMESE_VOICE,
        "speech_rate": payload.speech_rate or DEFAULT_VOICE_RATE,
        "daily_greeting_enabled": payload.daily_greeting_enabled if payload.daily_greeting_enabled is not None else True,
        "reminder_tone": payload.reminder_tone or "gentle",
        "favorite_topics": payload.favorite_topics or [],
        "custom_notes": payload.custom_notes or "",
        "updated_at": datetime.utcnow().isoformat()
    }
    all_prefs[str(elder_id)] = updated_dict
    _save_json_data(PREFERENCES_FILE, all_prefs)

    return {
        "success": True,
        "elder_id": elder_id,
        "preferences": updated_dict
    }


@router.delete("/preferences")
@router.delete("/companion/preferences")
def delete_companion_preferences(
    elder_id: int = Query(..., description="ID người cao tuổi cần xóa sở thích"),
    current_user: User = Depends(get_current_user_flexible),
    db: Session = Depends(get_db)
):
    """
    Xóa/đặt lại sở thích đồng hành của người cao tuổi về mặc định.
    Bảo vệ phân quyền: Người chăm sóc chỉ được thao tác với người cao tuổi được phân quyền.
    """
    require_elder_access(elder_id, current_user)
    elder = db.query(User).filter(User.id == elder_id, User.role == Role.ELDER).first()
    if not elder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người cao tuổi")

    all_prefs = _load_json_data(PREFERENCES_FILE)
    if str(elder_id) in all_prefs:
        del all_prefs[str(elder_id)]
        _save_json_data(PREFERENCES_FILE, all_prefs)

    return {
        "success": True,
        "elder_id": elder_id,
        "message": "Đã đặt lại sở thích đồng hành về mặc định thành công"
    }


class ClearSessionPayload(BaseModel):
    elder_id: Optional[int] = None
    session_id: Optional[str] = None


@router.post("/clear-session")
def clear_session_post(
    payload: Optional[ClearSessionPayload] = None,
    elder_id: Optional[int] = Query(None),
    session_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user_flexible),
    db: Session = Depends(get_db)
):
    """
    Làm mới phiên hội thoại đồng hành hiện tại của người cao tuổi qua POST.
    Bảo vệ RBAC: bắt buộc kiểm tra quyền truy cập người cao tuổi.
    """
    target_elder_id = None
    target_session_id = None
    if payload:
        target_elder_id = payload.elder_id
        target_session_id = payload.session_id
    if target_elder_id is None:
        target_elder_id = elder_id
    if target_session_id is None:
        target_session_id = session_id
    if target_elder_id is None and current_user.role == Role.ELDER:
        target_elder_id = current_user.id
    if target_elder_id is None:
        raise HTTPException(status_code=400, detail="Thiếu elder_id")

    require_elder_access(target_elder_id, current_user)
    elder = db.query(User).filter(User.id == target_elder_id, User.role == Role.ELDER).first()
    if not elder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người cao tuổi")

    clear_conversation_history(target_elder_id, session_id=target_session_id)
    return {
        "success": True,
        "elder_id": target_elder_id,
        "session_cleared": True,
        "session_id": target_session_id,
        "message": "Đã làm mới phiên hội thoại đồng hành của người cao tuổi"
    }


@router.delete("/companion/session/{elder_id}")
def clear_companion_session(
    elder_id: int,
    session_id: Optional[str] = Query(None, description="Mã phiên cần xóa (bỏ trống để xóa toàn bộ)"),
    current_user: User = Depends(get_current_user_flexible),
    db: Session = Depends(get_db)
):
    """
    Xóa phiên làm việc/trạng thái hội thoại đồng hành hiện tại của người cao tuổi.
    Bảo vệ phân quyền: Người chăm sóc chỉ được thao tác với người cao tuổi được phân quyền.
    """
    require_elder_access(elder_id, current_user)
    elder = db.query(User).filter(User.id == elder_id, User.role == Role.ELDER).first()
    if not elder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người cao tuổi")

    clear_conversation_history(elder_id, session_id=session_id)

    return {
        "success": True,
        "elder_id": elder_id,
        "session_cleared": True,
        "session_id": session_id,
        "message": "Đã làm mới phiên hội thoại đồng hành của người cao tuổi"
    }


# ==============================================================================
# ENDPOINT PHÁT ÂM THANH & XỬ LÝ GIỌNG NÓI
# ==============================================================================

@router.post("/speak")
async def speak_text(req: SpeakRequest, current_user: User = Depends(get_current_user)):
    """
    Tạo giọng đọc tiếng Việt chuẩn Edge-TTS từ văn bản bất kỳ.
    Có cache theo hash nội dung để phản hồi tức thời (< 10ms).
    Nếu chưa có trong cache thì sinh nhanh hoặc sinh nền, không bao giờ ném lỗi 500.
    """
    if not req.text or not req.text.strip():
        raise HTTPException(status_code=400, detail="Thiếu nội dung văn bản")
    voice = req.voice or DEFAULT_VIETNAMESE_VOICE
    rate = req.rate or DEFAULT_VOICE_RATE
    clean_text = req.text.strip()

    # 1. Trả về ngay nếu đã có trong cache (< 5ms)
    cached = get_cached_tts(clean_text, voice=voice, rate=rate)
    if cached:
        return {
            "success": True,
            "text": req.text,
            "audio_url": f"/storage/audio_cache/{cached}"
        }

    # 2. Thử sinh nhanh bằng Chị Google trong tối đa 1.5s
    tts_task = asyncio.create_task(text_to_speech(clean_text, voice=voice, rate=rate))
    try:
        audio_file = await asyncio.wait_for(asyncio.shield(tts_task), timeout=1.5)
        if audio_file:
            return {
                "success": True,
                "text": req.text,
                "audio_url": f"/storage/audio_cache/{audio_file}"
            }
    except asyncio.TimeoutError:
        logger.info("TTS trong /speak đang được sinh ngầm trong nền...")
    except Exception as e:
        logger.warning("Lỗi sinh âm thanh giọng Chị Google trong /speak: %s", e)

    return {
        "success": True,
        "text": req.text,
        "audio_url": None
    }


@router.post("/process")
async def process_voice(
    req: VoiceProcessRequest,
    current_user: User = Depends(get_current_user_flexible),
    db: Session = Depends(get_db)
):
    """
    Tiếp nhận câu nói tiếng Việt của người già, phân tích an toàn,
    sinh câu thoại phản hồi bằng giọng nói tiếng Việt Edge-TTS,
    đồng thời lưu vết vào Nhật ký kiểm toán y tế (InteractionLog).
    Bảo vệ xác thực qua JWT/Kiosk token và RBAC require_elder_access.
    """
    if not req.user_speech or not req.user_speech.strip():
        raise HTTPException(status_code=400, detail="Thiếu câu nói của người dùng")

    elder_id = req.elder_id
    if not elder_id:
        if current_user.role == Role.ELDER:
            elder_id = current_user.id
        elif current_user.role in [Role.CAREGIVER, Role.ADMIN]:
            if hasattr(current_user, "assigned_elders") and current_user.assigned_elders:
                elder_id = current_user.assigned_elders[0].id
            else:
                raise HTTPException(status_code=400, detail="Vui lòng cung cấp elder_id")
        else:
            raise HTTPException(status_code=400, detail="Vui lòng cung cấp elder_id")

    require_elder_access(elder_id, current_user)

    elder = db.query(User).filter(User.id == elder_id, User.role == Role.ELDER).first()
    if not elder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người cao tuổi")

    raw_name = elder.full_name or f"#{elder_id}"
    cleaned_name = re.sub(r'\(.*?\)', '', raw_name).strip()
    for prefix in ["Bác ", "Ông ", "Bà ", "Cụ "]:
        if cleaned_name.startswith(prefix):
            cleaned_name = cleaned_name[len(prefix):].strip()
    elder_display_name = f"Bác {cleaned_name}" if cleaned_name else "Bác"

    active_sch = db.query(Schedule).filter(
        Schedule.elder_id == elder_id,
        Schedule.is_active == True
    ).first()

    analysis = evaluate_safety_and_intent(req.user_speech)
    reply_text = analysis.get("reply_speech") or "Cháu đã ghi nhận thông tin của bác rồi ạ!"
    final_intent = analysis.get("intent", "GENERAL_TALK")
    steps_list = None
    notification_status = None
    caregiver_notified = False

    voice = req.voice or DEFAULT_VIETNAMESE_VOICE
    rate = req.rate or DEFAULT_VOICE_RATE

    # ASR text is conversational input, not an authenticated intake action.
    if analysis.get("intent") == "CONFIRM_INTAKE":
        final_intent = "CONFIRM_INTAKE"
        reply_text = (
            "Cháu đã ghi nhận lời Bác, nhưng chưa xác nhận cữ thuốc. Nếu Bác đã uống, "
            "Bác vui lòng chọn đúng cữ thuốc và bấm Xác nhận đã uống để ghi nhận ạ."
        )

    # Nếu phát hiện yêu cầu nguy hiểm hoặc triệu chứng cấp tính -> gửi cảnh báo khẩn và lưu vết theo ngày
    elif analysis.get("action") in ["EMERGENCY_ALERT", "REJECT_AND_NOTIFY_CAREGIVER"]:
        today_str = date.today().isoformat()
        now_time = datetime.now().strftime("%H:%M")

        # Deduplication check on retry within 5 seconds
        recent_log = None
        if req.request_id:
            existing_alert = db.query(SymptomLog).filter_by(
                elder_id=elder_id, alert_key=f"voice:{req.request_id}").first()
            if existing_alert:
                recent_log = existing_alert
        try:
            recent_threshold = datetime.utcnow() - timedelta(seconds=5)
            if not recent_log:
                recent_log = db.query(InteractionLog).filter(
                    InteractionLog.elder_id == elder_id,
                    InteractionLog.event_type == "alert",
                    InteractionLog.response_content == req.user_speech,
                    InteractionLog.timestamp >= recent_threshold
                ).first()
        except Exception:
            db.rollback()

        if not recent_log:
            # Kiểm tra nếu câu nói của Bác vừa có triệu chứng vừa có nội dung tâm sự/hỏi han
            chat_triggers = [
                "kể chuyện", "chuyện", "tâm sự", "nói chuyện", "nhớ", "buồn", "cô đơn",
                "cháu ơi", "hỏi", "đỡ đau", "cho vui", "làng quê", "cổ tích", "câu đố",
                "thế nào", "tại sao", "sao lại", "ở quê", "bầu bạn"
            ]
            has_chat = any(w in req.user_speech.lower() for w in chat_triggers) or len(req.user_speech.split()) >= 8
            if has_chat and analysis.get("intent") == "REPORT_SYMPTOM":
                history = get_conversation_history(elder_id, req.session_id)
                comp_reply = await get_smart_llm_reply(
                    f"Bác vừa báo triệu chứng [{analysis.get('pattern_matched', 'Triệu chứng cấp tính')}]. Cảnh báo đang được xử lý; chưa xác nhận gia đình đã nhận. Đồng thời Bác vừa nói: \"{req.user_speech}\". Hãy dặn Bác trực tiếp gọi số cấp cứu hoặc người thân khi cần và trả lời ngắn gọn.",
                    elder_name="Bác",
                    voice=voice,
                    history=history
                )
                if comp_reply and len(comp_reply) >= 15:
                    reply_text = f"Dạ thưa Bác, cháu đã ghi nhận triệu chứng; chưa xác nhận gia đình đã nhận cảnh báo. Bác hãy trực tiếp gọi số cấp cứu hoặc người thân nếu cần giúp đỡ. {comp_reply}"
                    save_conversation_turn(elder_id, req.user_speech, reply_text, req.session_id)

            # 1. Gửi Telegram alert an toàn độc lập với DB transaction
            alert_msg = (
                f"🚨 <b>CẢNH BÁO TỪ GIỌNG NÓI NGƯỜI CAO TUỔI!</b>\n"
                f"• Nội dung bác nói: \"{req.user_speech}\"\n"
                f"• Ngày ghi nhận: {today_str} lúc {now_time}\n"
                f"• Phân loại: {analysis.get('warning_reason', 'Cảnh báo an toàn')}\n"
                f"• Phản hồi AI: {reply_text}\n"
                f"👉 <i>Đề nghị gia đình chủ động liên hệ kiểm tra tình hình sức khỏe của bác!</i>"
            )
            # Persist the alert and delivery before provider I/O.
            try:
                symp = SymptomLog(
                    elder_id=elder_id,
                    symptom_name=analysis.get("pattern_matched", "Cảnh báo an toàn").capitalize(),
                    severity="Khẩn cấp",
                    description=f"Giọng nói ghi nhận: \"{req.user_speech}\"",
                    reported_date=today_str,
                    reported_time=now_time,
                    caregiver_notified=False,
                    alert_key=f"voice:{req.request_id}" if req.request_id else None,
                    caregiver_confirmed=False,
                    action_taken="Đã ghi nhận cảnh báo; chưa xác nhận người nhà đã nhận được.",
                    timestamp=datetime.utcnow(),
                )
                db.add(symp)
                log_entry = InteractionLog(
                    schedule_id=active_sch.id if active_sch else None,
                    elder_id=elder_id,
                    event_type="alert",
                    response_content=req.user_speech,
                    notes=f"Cảnh báo giọng nói ({today_str}): {analysis.get('warning_reason')} [PENDING]",
                    audio_url=None,
                    timestamp=datetime.utcnow()
                )
                db.add(log_entry)
                enqueue(db, symp, alert_msg)
                db.commit()
                broadcast_sync("symptom_alert", {
                    "event": "symptom_reported", "symptom": symp.to_dict(),
                    "message": f"🚨 CẢNH BÁO SỨC KHỎE: Bác vừa báo triệu chứng [{symp.symptom_name}] vào lúc {now_time} hôm nay!",
                    "timestamp": datetime.utcnow().isoformat()
                })
                await dispatch_for_symptom(symp.id)
                db.refresh(symp)
                notification_status = symp.notification_status
                caregiver_notified = symp.caregiver_notified
            except IntegrityError:
                db.rollback()
                existing_alert = (db.query(SymptomLog).filter_by(
                    elder_id=elder_id, alert_key=f"voice:{req.request_id}").first()
                    if req.request_id else None)
                notification_status = existing_alert.notification_status if existing_alert else "UNKNOWN"
                caregiver_notified = existing_alert.caregiver_notified if existing_alert else False
            except Exception:
                logger.exception("Lỗi lưu hoặc phát cảnh báo giọng nói")
                db.rollback()
                notification_status = "UNKNOWN"
        elif isinstance(recent_log, SymptomLog):
            notification_status = recent_log.notification_status
            caregiver_notified = recent_log.caregiver_notified
        else:
            notification_status = "UNKNOWN"
        reply_text = (
            "Dạ thưa Bác, hệ thống đã ghi nhận triệu chứng hoặc cảnh báo an toàn, nhưng chưa xác nhận người nhà đã nhận được. "
            "Nếu cần trợ giúp khẩn cấp, Bác hãy trực tiếp gọi số cấp cứu hoặc người thân ngay ạ!"
        )

    # Phân loại hỏi về thuốc trong ngày hoặc kế hoạch sinh hoạt hôm nay
    elif analysis.get("intent") == "INQUIRE_MEDICATION":
        text_lower = req.user_speech.lower()
        is_routine = any(k in text_lower for k in [
            "làm gì", "cần làm", "phải làm", "việc hôm nay", "hôm nay có việc gì",
            "kế hoạch", "nhiệm vụ", "hôm nay thế nào"
        ])

        meds = db.query(Medication).filter(
            Medication.elder_id == elder_id,
            Medication.is_active == True
        ).all()
        schedules = db.query(Schedule).filter(
            Schedule.elder_id == elder_id,
            Schedule.is_active == True
        ).all()

        if is_routine:
            final_intent = "INQUIRE_DAILY_ROUTINE"
            steps_list = [
                "Bác hãy nghỉ ngơi thoải mái, tránh xúc động hay làm việc nặng.",
                "Uống một ly nước lọc ấm và đo lại huyết áp buổi sáng."
            ]
            if meds:
                by_period = {}
                for m in meds:
                    p = (m.time_period or "Hàng ngày").capitalize()
                    by_period.setdefault(p, []).append(f"{m.name} ({m.dosage or '1 viên'})")
                med_parts = []
                for p, items in by_period.items():
                    med_parts.append(f"cữ {p.lower()}: {', '.join(items)}")
                    steps_list.append(f"Uống thuốc cữ {p.lower()}: {', '.join(items)}")
                med_summary = "; ".join(med_parts)
            elif schedules:
                med_parts = [f"cữ {s.time_period.lower()} lúc {s.target_time}" for s in schedules]
                for s in schedules:
                    steps_list.append(f"Uống thuốc cữ {s.time_period.lower()} lúc {s.target_time}")
                med_summary = "; ".join(med_parts)
            else:
                med_summary = "hiện chưa có cữ thuốc nào cần uống"
                steps_list.append("Ăn uống thanh đạm, đủ chất và giữ ấm cơ thể.")

            reply_text = (
                f"Dạ thưa {elder_display_name}, về kế hoạch hôm nay: "
                f"Về phần thuốc hôm nay, Bác cần uống {med_summary}. "
                f"Bác nghỉ ngơi thoải mái, tránh làm việc nặng và vận động nhẹ nhàng thư thái Bác nhé! "
                f"Cháu luôn ở bên Bác để hỗ trợ nhắc nhở cữ thuốc nhé ạ."
            )
        else:
            final_intent = "INQUIRE_MEDICATION"
            if meds:
                by_period = {}
                for m in meds:
                    p = (m.time_period or "Hàng ngày").capitalize()
                    by_period.setdefault(p, []).append(f"{m.name} ({m.dosage or '1 viên'})")
                summary_str = "; ".join(f"cữ {p.lower()} gồm có {', '.join(items)}" for p, items in by_period.items())
                reply_text = (
                    f"Dạ thưa {elder_display_name}, hiện tại trong danh mục thuốc Bác đang uống gồm có {len(meds)} loại: {summary_str}. "
                    f"Bác nhớ uống đúng giờ và uống cùng nước lọc ấm nhé ạ!"
                )
            elif schedules:
                sch_summaries = [f"cữ {s.time_period.lower()} lúc {s.target_time}" for s in schedules]
                reply_text = (
                    f"Dạ thưa {elder_display_name}, lịch uống thuốc hôm nay của Bác gồm có: {'; '.join(sch_summaries)}. "
                    f"Bác nhớ uống đúng giờ và uống kèm nước ấm nhé ạ!"
                )
            else:
                reply_text = (
                    f"Dạ thưa {elder_display_name}, hiện tại trong sổ theo dõi của Bác chưa có loại thuốc nào được ghi nhận. "
                    "Bác có thể nhờ con cháu cập nhật thêm đơn thuốc vào ứng dụng cho Bác nhé ạ!"
                )
        save_conversation_turn(elder_id, req.user_speech, reply_text, req.session_id)

    # Chào hỏi hoặc hỏi thông tin nhận dạng
    elif analysis.get("intent") in ["GREETING", "IDENTITY"]:
        final_intent = analysis.get("intent")
        reply_text = analysis.get("reply_speech")
        save_conversation_turn(elder_id, req.user_speech, reply_text, req.session_id)

    # Mọi câu hỏi ngoài luồng, chào hỏi, tâm sự, kiến thức hoặc không khớp intent nghiệp vụ -> chuyển đến LLM
    else:
        history = get_conversation_history(elder_id, req.session_id)
        needs_search = detect_search_need(req.user_speech)
        meds = db.query(Medication).filter(
            Medication.elder_id == elder_id,
            Medication.is_active == True
        ).all()
        med_names = [m.name for m in meds]

        llm_reply = await get_smart_llm_reply(
            req.user_speech,
            elder_name=elder_display_name,
            medications=med_names,
            time_context=f"{datetime.now().hour} giờ {datetime.now().minute} phút",
            weather_context=get_realtime_weather_summary(),
            voice=voice,
            use_grounding=needs_search,
            history=history
        )
        if llm_reply and len(llm_reply) >= 8:
            reply_text = llm_reply
        save_conversation_turn(elder_id, req.user_speech, reply_text, req.session_id)

    # Sinh âm thanh giọng đọc Chị Google cho phản hồi
    audio_file = get_cached_tts(reply_text, voice=voice, rate=rate)
    if not audio_file:
        tts_task = asyncio.create_task(text_to_speech(reply_text, voice=voice, rate=rate))
        try:
            audio_file = await asyncio.wait_for(asyncio.shield(tts_task), timeout=1.2)
        except asyncio.TimeoutError:
            logger.info("TTS trong /process đang tạo ngầm trong nền...")
        except Exception as tts_err:
            logger.warning("Timeout/lỗi khi sinh giọng Chị Google trong /process: %s", tts_err)

    return {
        "success": True,
        "is_safe": analysis.get("is_safe", True),
        "intent": final_intent,
        "action": analysis.get("action", "SAFE_GENERAL_REPLY"),
        "warning_reason": analysis.get("warning_reason"),
        "notification_status": notification_status,
        "caregiver_notified": caregiver_notified,
        "reply_speech": reply_text,
        "reply": reply_text,
        "steps": steps_list,
        "audio_url": f"/storage/audio_cache/{audio_file}" if audio_file else None
    }
