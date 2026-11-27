"""Telephony interface. A provider adapter has not been implemented yet."""
from typing import Dict, Any
from ...config import settings


class TelephonyClient:
    def __init__(self):
        self.provider = settings.TELEPHONY_PROVIDER

    def _unavailable(self) -> Dict[str, Any]:
        return {
            "success": False,
            "status": "UNAVAILABLE",
            "error_code": "NOT_IMPLEMENTED",
            "provider": self.provider,
            "detail": "Chưa tích hợp tổng đài thật; chưa thực hiện thao tác gọi điện.",
        }

    async def initiate_outbound_call(self, phone_number: str, patient_name: str,
                                     session_id: str, webhook_url: str) -> Dict[str, Any]:
        return self._unavailable()

    async def transfer_to_hotline(self, call_id: str, reason: str = "EMERGENCY_CODE_RED") -> Dict[str, Any]:
        return {**self._unavailable(), "transferred": False}

    async def hangup_call(self, call_id: str) -> bool:
        # No provider request has been made; never report a completed hangup.
        return False


telephony_client = TelephonyClient()
