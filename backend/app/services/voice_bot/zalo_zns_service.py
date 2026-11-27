"""ZNS interface. Sending requires an implemented adapter and approved templates."""
from typing import Dict, Any


class ZaloZnsService:
    def _unavailable(self) -> Dict[str, Any]:
        return {
            "success": False,
            "status": "UNAVAILABLE",
            "error_code": "NOT_IMPLEMENTED",
            "detail": "Chưa tích hợp gửi ZNS với mẫu đã được duyệt; chưa gửi tin nhắn.",
        }

    async def send_pre_call_notification(self, phone_number: str, patient_name: str,
                                         call_time_str: str, procedure_name: str) -> Dict[str, Any]:
        return self._unavailable()

    async def send_missed_call_fallback(self, phone_number: str, patient_name: str,
                                       patient_id: str) -> Dict[str, Any]:
        return self._unavailable()


zalo_zns_service = ZaloZnsService()
