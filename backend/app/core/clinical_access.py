import os
from fastapi import Depends, HTTPException, Response
from app.core.security import require_admin
from app.models.user import User


def clinical_demo_enabled() -> bool:
    return os.getenv("ENABLE_CLINICAL_DEMO", "false").lower() == "true" and os.getenv("ENV", "dev").lower() != "prod"


def require_clinical_demo(response: Response, user: User = Depends(require_admin)):
    if not clinical_demo_enabled():
        raise HTTPException(503, "Phân hệ lâm sàng hiện là bản minh họa, chưa được bật để vận hành.")
    response.headers["X-Data-Mode"] = "demo"
    return user
