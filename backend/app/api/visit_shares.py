"""Patient-authorized, short-lived visit summaries opened by scanning a QR code."""

import hashlib
import ipaddress
import io
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_elder_access
from app.database import get_db
from app.models.medication import Medication
from app.models.symptom_log import SymptomLog
from app.models.user import Role, User
from app.models.visit_share import VisitShare

router = APIRouter(prefix="/api/visit-shares", tags=["Visit shares"])


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class VisitCreate(BaseModel):
    elder_id: int
    reason: str = Field(min_length=1, max_length=500)
    symptom_details: str = Field(default="", max_length=3000)
    medical_history: str = Field(default="", max_length=3000)
    allergies: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=3000)

    @field_validator("reason")
    @classmethod
    def non_empty_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Vui lòng nhập lý do đi khám")
        return value


class QRRequest(BaseModel):
    url: str = Field(max_length=2048)


class ShareTokenRequest(BaseModel):
    token: str = Field(min_length=43, max_length=43)


class QRCreateRequest(ShareTokenRequest, QRRequest):
    pass


def find_share(token: str, db: Session) -> VisitShare:
    if len(token) != 43 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for c in token):
        raise HTTPException(404, "Không tìm thấy mã chia sẻ")
    share = db.query(VisitShare).filter(VisitShare.token_hash == token_hash(token)).first()
    if not share or share.revoked_at or share.expires_at <= utcnow():
        raise HTTPException(404, "Mã chia sẻ không tồn tại hoặc đã hết hạn")
    return share


@router.post("/")
def create_visit_share(payload: VisitCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_elder_access(payload.elder_id, user)
    elder = db.query(User).filter(
        User.id == payload.elder_id, User.role == Role.ELDER, User.is_active.is_(True)
    ).first()
    if not elder:
        raise HTTPException(404, "Không tìm thấy người bệnh")

    symptoms = db.query(SymptomLog).filter(SymptomLog.elder_id == elder.id).order_by(
        SymptomLog.timestamp.desc(), SymptomLog.id.desc()
    ).limit(20).all()
    medications = db.query(Medication).filter(
        Medication.elder_id == elder.id, Medication.is_active.is_(True)
    ).order_by(Medication.id).all()
    snapshot = {
        "patient_name": elder.full_name,
        "reason": payload.reason.strip(),
        "symptom_details": payload.symptom_details.strip(),
        "medical_history": payload.medical_history.strip(),
        "allergies": payload.allergies.strip(),
        "notes": payload.notes.strip(),
        "symptoms": [{
            "name": item.symptom_name, "severity": item.severity,
            "description": item.description, "date": item.reported_date,
            "time": item.reported_time,
        } for item in symptoms],
        "medications": [{
            "name": item.name, "dosage": item.dosage,
            "time_period": item.time_period, "instruction": item.instruction,
        } for item in medications],
    }
    token = secrets.token_urlsafe(32)
    share = VisitShare(
        elder_id=elder.id, created_by=user.id, token_hash=token_hash(token), snapshot=snapshot,
        expires_at=utcnow() + timedelta(hours=24),
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return {"id": share.id, "token": token, "expires_at": share.expires_at.isoformat() + "Z"}


@router.get("/")
def list_visit_shares(elder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_elder_access(elder_id, user)
    shares = db.query(VisitShare).filter(VisitShare.elder_id == elder_id).order_by(
        VisitShare.created_at.desc(), VisitShare.id.desc()
    ).limit(30).all()
    return [{
        "id": share.id,
        "reason": share.snapshot.get("reason", ""),
        "created_at": share.created_at.isoformat() + "Z",
        "expires_at": share.expires_at.isoformat() + "Z",
        "active": share.revoked_at is None and share.expires_at > utcnow(),
    } for share in shares]


def public_share_payload(token: str, response: Response, db: Session):
    share = find_share(token, db)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return {"created_at": share.created_at.isoformat() + "Z", "expires_at": share.expires_at.isoformat() + "Z", **share.snapshot}


@router.post("/public")
def read_visit_share_private(payload: ShareTokenRequest, response: Response, db: Session = Depends(get_db)):
    return public_share_payload(payload.token, response, db)


@router.get("/public/{token}")
def read_visit_share(token: str, response: Response, db: Session = Depends(get_db)):
    """Keep previously issued query-string links working until they expire."""
    return public_share_payload(token, response, db)


def qr_image_for_share(token: str, url: str, user: User, db: Session):
    share = find_share(token, db)
    require_elder_access(share.elder_id, user)
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        parsed.port
    except ValueError:
        raise HTTPException(400, "Liên kết QR không hợp lệ")
    if not host or parsed.netloc.endswith(":") or any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise HTTPException(400, "Liên kết QR thiếu tên miền hoặc cổng không hợp lệ")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host) or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            for label in host.rstrip(".").split(".")
        ):
            raise HTTPException(400, "Tên miền trong liên kết QR không hợp lệ")
    valid_host = host in {"localhost", "127.0.0.1"}
    if parsed.scheme != "https" and not (parsed.scheme == "http" and valid_host):
        raise HTTPException(400, "Liên kết QR phải dùng HTTPS")
    visit_in_fragment = parsed.fragment == f"visit={token}" and not parsed.query
    legacy_visit_in_query = parsed.query == f"visit={token}" and not parsed.fragment
    if parsed.username or parsed.password or parsed.path not in {"", "/"} or not (visit_in_fragment or legacy_visit_in_query):
        raise HTTPException(400, "Liên kết QR không hợp lệ")
    image = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage)
    output = io.BytesIO()
    image.save(output)
    return Response(output.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.post("/qr")
def create_qr_without_url_token(payload: QRCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return qr_image_for_share(payload.token, payload.url, user, db)


@router.post("/{token}/qr")
def qr_for_share(token: str, payload: QRRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Keep the legacy route for clients holding a previously issued share."""
    return qr_image_for_share(token, payload.url, user, db)


@router.delete("/{share_id}", status_code=204)
def revoke_share(share_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    share = db.query(VisitShare).filter(VisitShare.id == share_id).first()
    if not share:
        raise HTTPException(404, "Không tìm thấy mã chia sẻ")
    require_elder_access(share.elder_id, user)
    share.revoked_at = utcnow()
    db.commit()
