"""
MediGuard AI - Zalo OA (Official Account) & Zalo Mini App Service
Gửi báo cáo văn bản qua Zalo OA và lưu trạng thái phản hồi của nhà cung cấp.
Ảnh đối chiếu lưu trong MediGuard; không giả lập việc giao tin nhắn.
"""

import os
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional
import httpx

from app.config import STORAGE_DIR
from app.api.websocket import broadcast_sync

logger = logging.getLogger(__name__)

# File lưu trữ tin nhắn Zalo OA để không bị mất khi khởi động lại
ZALO_MESSAGES_FILE = STORAGE_DIR / "zalo_messages.json"

# Cấu hình Zalo OA từ môi trường
ZALO_OA_ID = os.getenv("ZALO_OA_ID", "")
ZALO_APP_ID = os.getenv("ZALO_APP_ID", "")
ZALO_ACCESS_TOKEN = os.getenv("ZALO_ACCESS_TOKEN", "")
DEFAULT_CAREGIVER_PHONE = os.getenv("DEFAULT_CAREGIVER_PHONE", "")


class ZaloSendError(Exception):
    def __init__(self, code, detail, http_status=502, delivery_status="FAILED"):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.http_status = http_status
        self.delivery_status = delivery_status


def recipient_ids():
    """Server-managed mapping of elder IDs to their caregiver's Zalo user ID."""
    try:
        mapping = json.loads(os.getenv("ZALO_RECIPIENT_IDS", "{}"))
    except (TypeError, ValueError):
        return {}
    if not isinstance(mapping, dict):
        return {}
    return {key: value.strip() for key, value in mapping.items()
            if isinstance(value, str) and value.strip()}


def integration_config():
    recipients = recipient_ids()
    missing = [
        name for name, present in (
            ("ZALO_OA_ID", bool(ZALO_OA_ID.strip())),
            ("ZALO_APP_ID", bool(ZALO_APP_ID.strip())),
            ("ZALO_ACCESS_TOKEN", bool(ZALO_ACCESS_TOKEN.strip())),
            ("ZALO_RECIPIENT_IDS", bool(recipients)),
        ) if not present
    ]
    configured = bool(ZALO_ACCESS_TOKEN.strip() and recipients)
    return {
        "zalo_oa_id": ZALO_OA_ID,
        "zalo_app_id": ZALO_APP_ID,
        "oa_name": "MediGuard AI - Chăm Sóc Cha Mẹ",
        "oa_verified": None,
        "status": "configured" if configured else "not_configured",
        "missing": missing,
        "description": "Đã có cấu hình gửi; chưa xác minh kết nối Zalo." if configured else "Chưa cấu hình token hoặc người nhận Zalo.",
        "webhook_status": "not_implemented",
    }


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ZaloService:
    def __init__(self):
        self._messages: List[Dict[str, Any]] = []
        self._load_messages()

    async def send_text_message(self, elder_id: int, text: str):
        """Emergency text alerts are unsupported until a verified OA flow exists."""
        raise ZaloSendError("UNSUPPORTED_ZALO_TEXT", "Emergency Zalo text delivery is not implemented.",
                            501, "FAILED")

    def _load_messages(self):
        """Nạp danh sách tin nhắn Zalo đã lưu từ storage."""
        if ZALO_MESSAGES_FILE.exists():
            try:
                with open(ZALO_MESSAGES_FILE, "r", encoding="utf-8") as f:
                    self._messages = json.load(f)
                # Earlier versions marked every local record as delivered, without proof.
                for message in self._messages:
                    if message.get("status") == "DELIVERED" and not message.get("provider_message_id"):
                        message["legacy_status"] = "DELIVERED"
                        message["status"] = "UNVERIFIED"
            except Exception as e:
                logger.warning(f"Không thể đọc zalo_messages.json: {e}")
                self._messages = []
        else:
            self._messages = []
            self._save_messages()

    def _save_messages(self):
        """Lưu danh sách tin nhắn vào storage."""
        try:
            with open(ZALO_MESSAGES_FILE, "w", encoding="utf-8") as f:
                json.dump(self._messages, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Lỗi ghi zalo_messages.json: {e}")

    def get_messages(self, elder_id: Optional[int] = None, limit: int = 50, allowed_elder_ids=None) -> List[Dict[str, Any]]:
        """Lấy danh sách tin nhắn Zalo OA, mới nhất lên đầu."""
        # Load once at startup: replacing these objects during an awaited send
        # detaches its result updates from the outbox that _save_messages writes.
        msgs = self._messages
        if allowed_elder_ids is not None:
            msgs = [m for m in msgs if m.get("elder_id") in allowed_elder_ids]
        if elder_id is not None:
            msgs = [m for m in msgs if m.get("elder_id") == elder_id]
        return sorted(msgs, key=lambda x: x.get("timestamp", ""), reverse=True)[:limit]

    def get_message(self, message_id: str):
        return next((m for m in self._messages if m.get("id") == message_id), None)

    async def send_pill_report(
        self,
        elder_name: str,
        elder_id: int,
        schedule_id: Optional[int],
        time_period: str,
        target_time: str,
        medications: List[str],
        captured_image_url: Optional[str] = None,
        reference_image_url: Optional[str] = None,
        cv_status: str = "UNVERIFIED",
        confidence_score: float = 0.0,
        elder_speech: Optional[str] = None,
        notes: Optional[str] = None,
        recipient_phone: Optional[str] = None,
        recipient_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Gửi báo cáo văn bản; lưu ảnh đối chiếu và kết quả gửi trong MediGuard.
        """
        import uuid
        msg_id = f"zalo_msg_{uuid.uuid4().hex[:10]}"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Không thay ảnh còn thiếu bằng ảnh minh họa.
        cap_img = captured_image_url
        ref_img = reference_image_url

        message = {
            "id": msg_id,
            "oa_name": "MediGuard AI - Chăm Sóc Cha Mẹ",
            "oa_avatar": "https://img.icons8.com/color/96/zalo.png",
            "recipient_phone": recipient_phone or DEFAULT_CAREGIVER_PHONE,
            "recipient_name": recipient_name or "",
            "recipient_user_id": recipient_ids().get(str(elder_id)),
            "elder_name": elder_name,
            "elder_id": elder_id,
            "schedule_id": schedule_id,
            "time_period": time_period,
            "target_time": target_time,
            "event_type": "PILL_REPORT",
            "captured_image_url": cap_img,
            "reference_image_url": ref_img,
            "cv_status": cv_status,
            "confidence_score": round(confidence_score, 2),
            "elder_speech": elder_speech or "",
            "medications": medications,
            "notes": notes or "",
            "status": "PENDING",
            "caregiver_confirmed": False,
            "confirmed_at": None,
            "timestamp": now_str,
        }

        # Lưu vào danh sách tin nhắn
        self._messages.insert(0, message)
        # Giữ tối đa 100 tin nhắn gần nhất
        if len(self._messages) > 100:
            self._messages = self._messages[:100]
        self._save_messages()

        try:
            if not ZALO_ACCESS_TOKEN.strip():
                raise ZaloSendError("NOT_CONFIGURED", "Chưa cấu hình token Zalo OA.", 503, "NOT_SENT")
            if not message["recipient_user_id"]:
                raise ZaloSendError("RECIPIENT_NOT_CONFIGURED", "Chưa cấu hình người nhận Zalo cho hồ sơ này.", 503, "NOT_SENT")
            message["provider_message_id"] = await self._call_zalo_openapi(message)
            # Provider acceptance does not prove delivery or that the recipient read it.
            message["status"] = "SENT"
        except ZaloSendError as exc:
            message.update(status=exc.delivery_status, error_code=exc.code,
                           error_detail=exc.detail, http_status=exc.http_status)
        self._save_messages()
        event = "zalo_message_sent" if message["status"] == "SENT" else "zalo_message_updated"
        broadcast_sync(event, message)
        logger.info("Zalo report %s: %s", msg_id, message["status"])
        return message

    async def confirm_message(self, message_id: str, caregiver_name: str = "Nguyễn Văn Nam") -> bool:
        """Con cái bấm nút 'Xác nhận an tâm' ngay trên tin nhắn Zalo."""
        for m in self._messages:
            if m["id"] == message_id:
                m["caregiver_confirmed"] = True
                m["confirmed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                m["notes"] = f"{m.get('notes', '')} • Người chăm sóc ({caregiver_name}) đã xác nhận trong MediGuard."
                self._save_messages()
                broadcast_sync("zalo_message_confirmed", {"message_id": message_id, "elder_id": m.get("elder_id"), "confirmed_at": m["confirmed_at"]})
                return True
        return False

    async def _call_zalo_openapi(self, message: Dict[str, Any]):
        """Gửi tin nhắn qua Zalo Official Account OpenAPI v3."""
        endpoint = "https://openapi.zalo.me/v3.0/oa/message/cs"
        headers = {
            "access_token": ZALO_ACCESS_TOKEN,
            "Content-Type": "application/json"
        }
        image_result = (f"Đối chiếu ảnh: {message['cv_status']} (độ tin cậy AI: "
                        f"{int(message['confidence_score'] * 100)}%)" if message['cv_status'] != "UNVERIFIED"
                        else "Đối chiếu ảnh: Chưa thực hiện hoặc chưa xác minh")
        speech_line = f"• Lời người cao tuổi: \"{message['elder_speech']}\"\n" if message['elder_speech'] else ""
        # Cấu hình payload tin nhắn Zalo OA
        payload = {
            "recipient": {
                "user_id": message["recipient_user_id"]
            },
            "message": {
                "text": f"🔔 [BÁO CÁO CỰC NHANH - CỮ {message['time_period'].upper()}]\n"
                        f"Hồ sơ: {message['elder_name']}\n"
                        f"• Thuốc: {', '.join(message['medications'])}\n"
                        f"• {image_result}\n"
                        f"{speech_line}\n"
                        f"{message['notes']}\n"
                        f"👉 Mở MediGuard để xem chi tiết báo cáo."
            }
        }
        if len(payload["message"]["text"]) > 2000:
            raise ZaloSendError("MESSAGE_TOO_LONG", "Nội dung tin Zalo vượt quá 2.000 ký tự.", 422, "NOT_SENT")
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(endpoint, json=payload, headers=headers)
                resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ZaloSendError("TIMEOUT", "Zalo chưa phản hồi; chưa xác định tin đã gửi hay chưa.", 504, "UNKNOWN") from exc
        except httpx.HTTPStatusError as exc:
            delivery_status = "UNKNOWN" if exc.response.status_code >= 500 else "FAILED"
            raise ZaloSendError("HTTP_ERROR", "Zalo trả lỗi; chưa xác nhận gửi thành công.", delivery_status=delivery_status) from exc
        except httpx.RequestError as exc:
            raise ZaloSendError("NETWORK_ERROR", "Mất kết nối Zalo; chưa xác định tin đã gửi hay chưa.", delivery_status="UNKNOWN") from exc
        try:
            result = resp.json()
        except ValueError as exc:
            raise ZaloSendError("INVALID_RESPONSE", "Phản hồi Zalo không hợp lệ.", delivery_status="UNKNOWN") from exc
        if not isinstance(result, dict) or type(result.get("error")) is not int:
            raise ZaloSendError("INVALID_RESPONSE", "Phản hồi Zalo không hợp lệ.", delivery_status="UNKNOWN")
        if result["error"] != 0:
            raise ZaloSendError("PROVIDER_REJECTED", "Zalo từ chối tin nhắn; kiểm tra token và quyền gửi tới người nhận.")
        data = result.get("data")
        message_id = data.get("message_id") if isinstance(data, dict) else None
        if not isinstance(message_id, str) or not message_id.strip():
            raise ZaloSendError("INVALID_RESPONSE", "Zalo chưa trả mã tin nhắn xác nhận.", delivery_status="UNKNOWN")
        return message_id


# Singleton instance
zalo_service = ZaloService()
