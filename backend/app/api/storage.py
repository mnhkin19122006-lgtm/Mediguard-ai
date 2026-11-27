import re
import os
import mimetypes
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Cookie, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import STORAGE_DIR
from app.models.user import User, Role
from app.models.medication import Medication
from app.models.schedule import Schedule
from app.models.interaction_log import InteractionLog
from app.models.stored_file import StoredFile
from app.core.security import get_current_user, security_scheme
from fastapi.security import HTTPAuthorizationCredentials

router = APIRouter(tags=["Storage"])

ALLOWED_CATEGORIES = {
    "reference_images",
    "captured_images",
    "uploaded_checks",
    "audio_cache"
}


def get_optional_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    media_session: Optional[str] = Cookie(None, alias="mediguard_media_session"),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """Authenticate media with a header or a same-site HttpOnly session cookie."""
    try:
        credential = auth
        if not credential and media_session:
            credential = HTTPAuthorizationCredentials(scheme="Bearer", credentials=media_session)
        return get_current_user(auth=credential, db=db)
    except HTTPException:
        return None


def _serve_file_secure(category: str, filename: str, current_user: Optional[User], db: Session):
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thư mục lưu trữ không tồn tại hoặc không được phép truy cập"
        )

    # 1. Chống Path Traversal
    if not filename or ".." in filename or "/" in filename or "\\" in filename or "\x00" in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tên tệp không hợp lệ (phát hiện ký tự path traversal)"
        )

    category_dir = (STORAGE_DIR / category).resolve()
    target_path = (category_dir / filename).resolve()

    if category_dir not in target_path.parents and target_path != category_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Đường dẫn tệp nằm ngoài thư mục cho phép"
        )

    if not target_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tệp không tồn tại"
        )

    # Đối với dữ liệu hình ảnh nhạy cảm của người bệnh: bắt buộc phải có tài khoản xác thực
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực tài khoản để truy cập tài nguyên y tế"
        )

    # 2. Phân quyền và kiểm tra IDOR tài nguyên hình ảnh
    if current_user.role == Role.ADMIN:
        # Admin có toàn quyền xem các tệp lưu trữ
        pass
    elif category == "audio_cache":
        # Legacy TTS cache has no owner metadata. Restrict it to authenticated
        # sessions until per-user audio ownership is available.
        pass
    elif (ownership := db.query(StoredFile).filter_by(category=category, filename=filename).first()) is not None:
        allowed = (current_user.can_access_elder(ownership.elder_id) if ownership.elder_id is not None
                   else ownership.owner_user_id == current_user.id)
        if not allowed:
            raise HTTPException(403, "Không có quyền truy cập tệp này")
    elif category == "reference_images":
        # Kiểm tra xem ảnh mẫu này thuộc thuốc hay cữ thuốc của người cao tuổi nào
        med = db.query(Medication).filter(Medication.reference_image == filename).first()
        sch = db.query(Schedule).filter(Schedule.reference_image == filename).first()

        if med:
            if not current_user.can_access_elder(med.elder_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Không có quyền truy cập tệp hình ảnh của người cao tuổi này"
                )
        elif sch:
            if not current_user.can_access_elder(sch.elder_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Không có quyền truy cập tệp hình ảnh của người cao tuổi này"
                )
        else:
            # Ảnh thuốc mẫu chung trong danh mục chuẩn (e.g. ref_amlodipine.jpg)
            # Người dùng đã đăng nhập hợp lệ được phép xem
            from app.api.drugs import DRUG_DATABASE
            catalog_files = {item.get("image_url", "") for item in DRUG_DATABASE}
            if f"/storage/reference_images/{filename}" not in catalog_files:
                raise HTTPException(403, "Tệp chưa có thông tin chủ sở hữu")

    elif category in ["captured_images", "uploaded_checks"]:
        # Kiểm tra liên kết elder qua tên tệp hoặc nhật ký
        elder_id_match = re.search(r"elder_(\d+)", filename)
        if elder_id_match:
            elder_id = int(elder_id_match.group(1))
            if not current_user.can_access_elder(elder_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Không có quyền truy cập ảnh chụp của người cao tuổi này"
                )
        else:
            log_entry = db.query(InteractionLog).filter(InteractionLog.notes.contains(filename, autoescape=True)).first()
            if log_entry and log_entry.elder_id:
                if not current_user.can_access_elder(log_entry.elder_id):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Không có quyền truy cập ảnh chụp của người cao tuổi này"
                    )
            else:
                raise HTTPException(403, "Tệp chưa có thông tin chủ sở hữu")

    mime_type, _ = mimetypes.guess_type(str(target_path))
    return FileResponse(path=str(target_path), media_type=mime_type or "application/octet-stream")


@router.get("/storage/{category}/{filename}")
def get_storage_file(
    category: str,
    filename: str,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db)
):
    """
    Endpoint tải/stream file an toàn từ /storage (thay thế mount StaticFiles công khai).
    Tự động hỗ trợ stream audio_cache cho audio element và phân quyền chặt chẽ các file ảnh y tế.
    """
    return _serve_file_secure(category, filename, current_user, db)


@router.get("/api/storage/{category}/{filename}")
def get_api_storage_file(
    category: str,
    filename: str,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db)
):
    """
    Bí danh cho endpoint tải tệp qua tiền tố /api/storage/.
    """
    return _serve_file_secure(category, filename, current_user, db)
