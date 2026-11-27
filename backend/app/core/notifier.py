import httpx
import logging
import re
from app.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

logger = logging.getLogger(__name__)
# httpx logs full Telegram URLs (including the bot token) at INFO.
logging.getLogger("httpx").setLevel(logging.WARNING)


def _public_alert_text(message: str) -> str:
    text = re.sub(r"(?im)\bPRIVATE_NOTE:[^\r\n]*", "", message)
    return re.sub(r"<[^>]*>", "", text).strip()

class TelegramDeliveryUnknown(Exception):
    """The provider may have accepted the request before transport failed."""


async def send_telegram_alert(message: str, *, raise_on_unknown: bool = False) -> bool:
    """
    Gửi cảnh báo đến nhóm chat hoặc tài khoản Telegram của Người chăm sóc.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning("Chưa cấu hình TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID. Bỏ qua gửi thông báo Telegram.")
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": f"🚨 [CẢNH BÁO MEDIGUARD AI]\n\n{_public_alert_text(message)}",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, json=payload)
            if res.status_code == 200:
                try:
                    accepted = res.json().get("ok") is True
                except (ValueError, AttributeError):
                    accepted = False
                if accepted:
                    logger.info("Telegram accepted alert request.")
                    return True
                logger.error("Telegram response did not confirm acceptance")
                return False
            else:
                logger.error("Lỗi gửi Telegram: HTTP %s", res.status_code)
                return False
    except (httpx.TimeoutException, httpx.RequestError) as e:
        logger.error("Telegram transport outcome unknown: %s", type(e).__name__)
        if raise_on_unknown:
            raise TelegramDeliveryUnknown(type(e).__name__) from e
        return False
    except Exception as e:
        logger.error("Ngoại lệ khi gửi cảnh báo Telegram: %s", type(e).__name__)
        return False


def alert_caregiver(title: str, message: str, level: str = "WARNING") -> None:
    """
    Gửi cảnh báo đến người chăm sóc qua logging, console và Telegram chạy ngầm.
    """
    logger.warning(f"[{level}] {title}: {message}")
    print(f"[{level}] {title}: {message}")
    import asyncio
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(send_telegram_alert(f"{title}\n{message}"))
    except RuntimeError:
        pass

