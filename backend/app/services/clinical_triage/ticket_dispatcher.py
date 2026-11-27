# ==============================================================================
# MEDIGUARD CARE - TICKET DISPATCHER & REAL-TIME WEBSOCKET BROADCASTER
# Manages ticket lifecycle and broadcasts live alerts to nurse dashboards
# ==============================================================================

import logging
from typing import Dict, Any, List, Set
from datetime import datetime
from ...schemas.triage_schema import TriageLevel, TicketStatus
from app.database import SessionLocal
from app.core.security import user_from_token
from app.models.user import Role

logger = logging.getLogger(__name__)


class TicketDispatcher:
    """
    Điều phối phân công phiếu cảnh báo y tế và phát sóng sự kiện thời gian thực (WebSockets/SSE)
    """

    def __init__(self):
        self.active_websockets = {}

    def register_client(self, websocket: Any, token: str):
        self.active_websockets[websocket] = token
        logger.info(f"[WEBSOCKET] Client kết nối Dashboard mới. Tổng clients: {len(self.active_websockets)}")

    def unregister_client(self, websocket: Any):
        self.active_websockets.pop(websocket, None)
        logger.info(f"[WEBSOCKET] Client ngắt kết nối. Còn lại: {len(self.active_websockets)}")

    async def broadcast_ticket_event(self, event_type: str, ticket_data: Dict[str, Any]):
        """
        Bắn sự kiện cảnh báo tức thời tới màn hình Dashboard của Điều dưỡng & Bác sĩ
        """
        payload = {
            "event": event_type,
            "timestamp": datetime.utcnow().isoformat(),
            "ticket": ticket_data
        }

        logger.info(
            f"[DISPATCHER] Phát sóng sự kiện '{event_type}' cho phiếu {ticket_data.get('ticket_id')} "
            f"(Mức: {ticket_data.get('priority_level')})"
        )

        for client in list(self.active_websockets):
            try:
                with SessionLocal() as db:
                    user = user_from_token(self.active_websockets[client], db)
                    if user.role != Role.ADMIN:
                        raise PermissionError("Admin access revoked")
                from fastapi.encoders import jsonable_encoder
                await client.send_json(jsonable_encoder(payload))
            except Exception as e:
                logger.error(f"[WEBSOCKET ERROR] Lỗi khi gửi event: {e}")
                self.active_websockets.pop(client, None)
                await client.close(code=1008)


ticket_dispatcher = TicketDispatcher()
