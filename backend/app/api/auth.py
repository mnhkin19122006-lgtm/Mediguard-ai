from typing import Optional, List
from datetime import timedelta
from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User, Role, caregiver_elder_link
from app.core.security import verify_password, get_password_hash, create_access_token, verify_kiosk_pin, get_current_user, require_elder_access
from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.services.medication_time import patient_zone
from app.services.occurrence_service import synchronize_occurrences_for_schedule_change
from app.models.schedule import Schedule

router = APIRouter(prefix="/api/auth", tags=["Auth"])
_pin_attempts = defaultdict(deque)
_pin_attempts_lock = Lock()
_PIN_WINDOW_SECONDS = 15 * 60
_PIN_MAX_FAILURES = 5


@router.post("/media-session")
def create_media_session(request: Request, response: Response, current_user: User = Depends(get_current_user)):
    token = create_access_token({"user_id": current_user.id}, expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie("mediguard_media_session", token, max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                        httponly=True, secure=secure, samesite="strict", path="/")
    return {"success": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("mediguard_media_session", path="/", samesite="strict")
    return {"success": True}

class LoginRequest(BaseModel):
    username: str
    password: str

class RegisterRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "ELDER"
    phone_number: Optional[str] = None


class ElderCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=200)
    phone_number: Optional[str] = None


class CaregiverCreateRequest(ElderCreateRequest):
    elder_id: int

class PinVerifyRequest(BaseModel):
    pin: str

class ElderTimezoneRequest(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    phone_number: Optional[str] = None
    timezone: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    full_name: str
    role: str
    username: str
    phone_number: Optional[str] = None

class UserProfileResponse(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    phone_number: Optional[str] = None
    timezone: Optional[str] = None

@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username.strip()).first()
    if not user or not user.is_active or not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập hoặc mật khẩu không chính xác"
        )
    token = create_access_token(data={"sub": user.username, "role": user.role, "user_id": user.id})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "full_name": user.full_name,
        "role": user.role,
        "username": user.username,
        "phone_number": user.phone_number,
    }

@router.post("/register", response_model=TokenResponse)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    cleaned_username = req.username.strip()
    if not cleaned_username or not req.password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu")
    
    existing = db.query(User).filter(User.username == cleaned_username).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tên đăng nhập này đã được sử dụng")

    role = (req.role or "ELDER").strip().upper()
    if role not in {Role.ELDER, Role.CAREGIVER}:
        raise HTTPException(status_code=403, detail="Không được tự đăng ký vai trò này")

    new_user = User(
        username=cleaned_username,
        full_name=req.full_name.strip() or cleaned_username,
        hashed_password=get_password_hash(req.password),
        role=role,
        phone_number=req.phone_number
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_access_token(data={"sub": new_user.username, "role": new_user.role, "user_id": new_user.id})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": new_user.id,
        "full_name": new_user.full_name,
        "role": new_user.role,
        "username": new_user.username,
        "phone_number": new_user.phone_number,
    }


@router.patch("/me", response_model=UserProfileResponse)
def update_my_profile(req: ProfileUpdateRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    full_name = req.full_name.strip()
    if not full_name:
        raise HTTPException(status_code=422, detail="Họ tên không được để trống")
    current_user.full_name = full_name
    current_user.phone_number = req.phone_number.strip() if req.phone_number else None
    timezone_changed = False
    if "timezone" in req.model_fields_set and current_user.role == Role.ELDER:
        if req.timezone is None:
            raise HTTPException(status_code=422, detail="Timezone cannot be cleared")
        try:
            patient_zone(type("ZoneRequest", (), {"timezone": req.timezone})())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        timezone_changed = current_user.timezone != req.timezone
        current_user.timezone = req.timezone
    db.commit()
    if timezone_changed:
        for schedule in db.query(Schedule).filter_by(elder_id=current_user.id).all():
            synchronize_occurrences_for_schedule_change(db, schedule.id)
    db.refresh(current_user)
    return current_user

@router.get("/elders", response_model=List[UserProfileResponse])
def get_elders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Trả về danh sách riêng người cao tuổi để người thân chọn hồ sơ quản lý."""
    query = db.query(User).filter(User.role == Role.ELDER, User.is_active.is_(True))
    if current_user.role == Role.ELDER:
        query = query.filter(User.id == current_user.id)
    elif current_user.role != Role.ADMIN:
        query = query.filter(User.id.in_(
            db.query(caregiver_elder_link.c.elder_id).filter(
                caregiver_elder_link.c.caregiver_id == current_user.id
            )
        ))
    elders = query.all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "phone_number": u.phone_number,
            "timezone": u.timezone,
        }
        for u in elders
    ]

@router.patch("/elders/{elder_id}/timezone", response_model=UserProfileResponse)
def verify_elder_timezone(
    elder_id: int,
    req: ElderTimezoneRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record an explicit patient timezone verification by an authorized caregiver."""
    if current_user.role not in (Role.CAREGIVER, Role.ADMIN):
        raise HTTPException(status_code=403, detail="Cần tài khoản người chăm sóc để xác minh múi giờ")
    require_elder_access(elder_id, current_user)
    elder = db.query(User).filter(User.id == elder_id, User.role == Role.ELDER, User.is_active.is_(True)).first()
    if elder is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ người cao tuổi")
    zone_name = req.timezone.strip()
    if not zone_name:
        raise HTTPException(status_code=422, detail="Vui lòng chọn múi giờ IANA của người cao tuổi")
    try:
        patient_zone(type("ZoneRequest", (), {"timezone": zone_name})())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if elder.timezone and elder.timezone != zone_name:
        raise HTTPException(status_code=409, detail="Đổi múi giờ đã xác minh cần đối chiếu lịch và occurrence hiện có")
    if elder.timezone != zone_name:
        elder.timezone = zone_name
        db.commit()
        db.refresh(elder)
    return elder


@router.post("/elders", response_model=UserProfileResponse, status_code=201)
def create_linked_elder(req: ElderCreateRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Create an elder account and link it to the signed-in caregiver atomically."""
    if current_user.role != Role.CAREGIVER:
        raise HTTPException(status_code=403, detail="Chỉ người chăm sóc được tạo hồ sơ người thân")
    username = req.username.strip()
    full_name = req.full_name.strip()
    if not username or not full_name:
        raise HTTPException(status_code=422, detail="Vui lòng nhập họ tên và tên tài khoản")
    if db.query(User.id).filter(User.username == username).first():
        raise HTTPException(status_code=400, detail="Tên tài khoản này đã được sử dụng")
    elder = User(
        username=username,
        full_name=full_name,
        hashed_password=get_password_hash(req.password),
        role=Role.ELDER,
        phone_number=req.phone_number.strip() if req.phone_number else None,
    )
    current_user.assigned_elders.append(elder)
    db.commit()
    db.refresh(elder)
    return elder


@router.get("/elders/{elder_id}/caregivers", response_model=List[UserProfileResponse])
def get_elder_caregivers(elder_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_elder_access(elder_id, current_user)
    return db.query(User).join(
        caregiver_elder_link, User.id == caregiver_elder_link.c.caregiver_id
    ).filter(
        caregiver_elder_link.c.elder_id == elder_id,
        User.role == Role.CAREGIVER,
        User.is_active.is_(True),
    ).order_by(User.id).all()


@router.post("/caregivers", response_model=UserProfileResponse, status_code=201)
def create_linked_caregiver(req: CaregiverCreateRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != Role.CAREGIVER:
        raise HTTPException(status_code=403, detail="Chỉ người chăm sóc được thêm người đồng chăm sóc")
    require_elder_access(req.elder_id, current_user)
    elder = db.query(User).filter(User.id == req.elder_id, User.role == Role.ELDER, User.is_active.is_(True)).first()
    if not elder:
        raise HTTPException(status_code=404, detail="Không tìm thấy người thân")
    username = req.username.strip()
    full_name = req.full_name.strip()
    if not username or not full_name:
        raise HTTPException(status_code=422, detail="Vui lòng nhập họ tên và tên tài khoản")
    if db.query(User.id).filter(User.username == username).first():
        raise HTTPException(status_code=400, detail="Tên tài khoản này đã được sử dụng")
    caregiver = User(
        username=username,
        full_name=full_name,
        hashed_password=get_password_hash(req.password),
        role=Role.CAREGIVER,
        phone_number=req.phone_number.strip() if req.phone_number else None,
    )
    caregiver.assigned_elders.append(elder)
    db.add(caregiver)
    db.commit()
    db.refresh(caregiver)
    return caregiver

@router.get("/users", response_model=List[UserProfileResponse])
def get_users(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Trả về danh sách tài khoản đã có để tiện chọn nhanh khi đăng nhập."""
    query = db.query(User).filter(User.is_active.is_(True))
    if current_user.role != Role.ADMIN:
        query = query.filter(User.id == current_user.id)
    users = query.all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "phone_number": u.phone_number
        }
        for u in users
    ]

@router.post("/verify-pin")
def verify_pin(req: PinVerifyRequest, current_user: User = Depends(get_current_user)):
    """
    Xác thực mã PIN 4 số trên màn hình Kiosk để người nhà truy cập
    chế độ cấu hình mà không cần đăng nhập lại tài khoản.
    """
    now = monotonic()
    with _pin_attempts_lock:
        attempts = _pin_attempts[current_user.id]
        while attempts and now - attempts[0] >= _PIN_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= _PIN_MAX_FAILURES:
            raise HTTPException(status_code=429, detail="Thử PIN quá nhiều lần. Vui lòng thử lại sau")
    is_valid = verify_kiosk_pin(req.pin)
    if not is_valid:
        with _pin_attempts_lock:
            _pin_attempts[current_user.id].append(now)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Mã PIN không đúng")
    with _pin_attempts_lock:
        _pin_attempts.pop(current_user.id, None)
    family_token = create_access_token(
        data={
            "user_id": current_user.id,
            "role": current_user.role,
            "scope": "family_pin_confirm"
        },
        expires_delta=timedelta(minutes=15),
    )
    return {"success": True, "message": "Xác thực mã PIN thành công", "family_token": family_token}

