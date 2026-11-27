import asyncio
import json
import logging
import time
from typing import Set, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from app.database import SessionLocal
from app.core.security import websocket_token, user_from_token
from app.models.user import Role
from app.models.schedule import Schedule
from app.models.medication import Medication
from app.models.call_report import AICallReport
from app.models.delivery import ReminderDelivery, DeliveryStatus
from app.models.occurrence import MedicationOccurrence, OccurrenceStatus
from datetime import datetime, timedelta

logger = logging.getLogger("mediguard.websocket")

router = APIRouter(prefix="/api/ws", tags=["WebSocket"])

_main_loop: Optional[asyncio.AbstractEventLoop] = None


def set_main_loop(loop: asyncio.AbstractEventLoop):
    """
    Lưu tham chiếu đến main asyncio event loop để các hàm đồng bộ (sync worker threads)
    gọi broadcast an toàn và tức thời.
    """
    global _main_loop
    _main_loop = loop


class ConnectionManager:
    def __init__(self):
        self.active_connections = {}

    async def connect(self, websocket: WebSocket):
        token = websocket_token(websocket)
        try:
            with SessionLocal() as db:
                user = user_from_token(token, db)
        except HTTPException:
            await websocket.close(code=1008)
            return False
        await websocket.accept(subprotocol="mediguard" if "mediguard" in websocket.scope.get("subprotocols", []) else None)
        self.active_connections[websocket] = token
        logger.info(f"WebSocket client connected. Total clients: {len(self.active_connections)}")
        # Gửi thông điệp kết nối thành công với time server
        await websocket.send_json({
            "type": "connection_established",
            "message": "Connected to MediGuard AI Real-time Hub (Zero-Latency Max Ping)",
            "timestamp": time.time(),
            "active_clients": len(self.active_connections)
        })
        if user.role == Role.ELDER:
            with SessionLocal() as db:
                pending = db.query(ReminderDelivery, MedicationOccurrence, Schedule).join(
                    MedicationOccurrence, ReminderDelivery.occurrence_id == MedicationOccurrence.id
                ).join(Schedule, MedicationOccurrence.schedule_id == Schedule.id).filter(
                    MedicationOccurrence.elder_id == user.id,
                    MedicationOccurrence.status == OccurrenceStatus.TRIGGERED,
                    MedicationOccurrence.timezone_verified.is_(True),
                    Schedule.is_active.is_(True),
                    ReminderDelivery.status.in_([DeliveryStatus.PENDING, DeliveryStatus.SENDING]),
                    MedicationOccurrence.scheduled_at_utc >= datetime.utcnow() - timedelta(hours=24),
                ).all()
                for delivery, occurrence, schedule in pending:
                    await websocket.send_json({"type": "incoming_call", "data": {
                        "delivery_id": delivery.id, "elder_id": user.id,
                        "schedule_id": schedule.id, "scheduled_time": schedule.target_time,
                        "time_period": schedule.time_period, "call_type": "AUTOMATIC_REMINDER",
                    }})
        return True

    def disconnect(self, websocket: WebSocket):
        self.active_connections.pop(websocket, None)
        logger.info(f"WebSocket client disconnected. Total clients: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        """
        Phát sóng song song (Parallel broadcast) tới tất cả client đang kết nối với zero-latency
        """
        if not self.active_connections:
            return

        dead_connections = set()

        async def _send(connection: WebSocket):
            try:
                # Recheck account, token expiry and current family links for every event.
                with SessionLocal() as db:
                    user = user_from_token(self.active_connections[connection], db)
                    payload = message.get("data", {})
                    elder_id = payload.get("elder_id") or (payload.get("symptom") or {}).get("elder_id")
                    if elder_id is None:
                        for key, model in (("schedule_id", Schedule), ("medication_id", Medication), ("report_id", AICallReport)):
                            if payload.get(key) is not None:
                                record = db.get(model, payload[key])
                                elder_id = record.elder_id if record else None
                                break
                    if user.role != Role.ADMIN and (elder_id is None or not user.can_access_elder(elder_id)):
                        return
                await connection.send_json(message)
            except HTTPException:
                dead_connections.add(connection)
                await connection.close(code=1008)
            except Exception as e:
                logger.warning(f"Error sending message to websocket: {e}")
                dead_connections.add(connection)

        # Phát đồng thời tới tất cả connection thay vì tuần tự
        await asyncio.gather(
            *[_send(conn) for conn in list(self.active_connections)],
            return_exceptions=True
        )

        for dead in dead_connections:
            self.active_connections.pop(dead, None)


manager = ConnectionManager()
ws_manager = manager


def broadcast_sync(event_type: str, payload: dict):
    """
    Hàm tiện ích đồng bộ để gọi từ các route handlers sync hoặc background worker thread.
    Sử dụng run_coroutine_threadsafe đảm bảo tin nhắn được phát đi ngay lập tức.
    """
    message = {
        "type": event_type,
        "data": payload,
        "timestamp": time.time()
    }
    # 1. Thử dùng loop chính đã lưu từ startup lifespan
    global _main_loop
    if _main_loop and _main_loop.is_running():
        try:
            asyncio.run_coroutine_threadsafe(manager.broadcast(message), _main_loop)
            return
        except Exception as e:
            logger.debug(f"run_coroutine_threadsafe warning: {e}")

    # 2. Dự phòng nếu đang chạy trong async context hiện hành
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(manager.broadcast(message))
    except RuntimeError:
        pass


async def notify_realtime_update(event_type: str, data: dict):
    """
    Hàm phát sóng bất đồng bộ sự kiện qua WebSocket tới tất cả client đang kết nối.
    """
    message = {
        "type": event_type,
        "data": data,
        "timestamp": time.time()
    }
    await manager.broadcast(message)


@router.get("/ping")
def ws_ping_http():
    """
    Endpoint HTTP Ping siêu tốc phục vụ đo độ trễ mạng cực thấp (< 1ms trên localhost)
    """
    return {
        "status": "ok",
        "pong": True,
        "mode": "maxping",
        "timestamp": time.time(),
        "active_clients": len(manager.active_connections)
    }


@router.websocket("/updates")
async def websocket_endpoint(websocket: WebSocket):
    if not await manager.connect(websocket):
        return
    try:
        while True:
            # Lắng nghe ping / message từ client để duy trì kết nối và tính RTT chuẩn xác
            data = await websocket.receive_text()
            try:
                parsed = json.loads(data)
                msg_type = parsed.get("type")
                if msg_type == "ping":
                    # Echo lại client_time để client tính chính xác Round-Trip-Time (RTT)
                    client_time = parsed.get("client_time")
                    await websocket.send_json({
                        "type": "pong",
                        "client_time": client_time,
                        "server_time": time.time(),
                        "active_clients": len(manager.active_connections)
                    })
                elif msg_type == "delivery_ack":
                    delivery_id = parsed.get("delivery_id")
                    if type(delivery_id) is not int or delivery_id <= 0:
                        continue
                    with SessionLocal() as db:
                        user = user_from_token(manager.active_connections[websocket], db)
                        delivery = db.get(ReminderDelivery, delivery_id)
                        if delivery:
                            occurrence = db.get(MedicationOccurrence, delivery.occurrence_id)
                            if user.role == Role.ELDER and occurrence and occurrence.elder_id == user.id:
                                if delivery.status in (DeliveryStatus.PENDING, DeliveryStatus.SENDING):
                                    delivery.status = DeliveryStatus.DELIVERED
                                    delivery.delivered_at = datetime.utcnow()
                                    db.commit()
                else:
                    await websocket.send_json({
                        "type": "ack",
                        "raw": data,
                        "timestamp": time.time()
                    })
            except Exception:
                await websocket.send_json({"type": "ack", "raw": data})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)
