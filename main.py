"""SaaS Hunter Bot — entry point."""

import asyncio
import logging
import socket
import ssl

import aiohttp
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import main_router
from bot.middlewares import UserRegistrationMiddleware
from config import settings
from db.session import init_db
from ingestors.telegram_client import start_client, stop_client
from scheduler.tasks import create_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logging.getLogger("ai.analyzer").setLevel(logging.DEBUG)
logger = logging.getLogger(__name__)

WARP_PROXY = "http://127.0.0.1:40000"
FALLBACK_PROXIES = [
    "http://127.0.0.1:40000",   # Cloudflare WARP
    "http://127.0.0.1:7890",    # Clash
    "socks5://127.0.0.1:1080",  # V2Ray / common SOCKS5
    "http://127.0.0.1:8080",    # generic HTTP proxy
]


def _can_reach_telegram() -> bool:
    """Quick TCP check — returns True if api.telegram.org:443 is reachable."""
    try:
        with socket.create_connection(("api.telegram.org", 443), timeout=4):
            return True
    except OSError:
        return False


def _detect_proxy() -> str | None:
    """Return the first locally running proxy, or None if not found."""
    for proxy in FALLBACK_PROXIES:
        host = proxy.split("://")[1].split(":")[0]
        port = int(proxy.split(":")[-1])
        try:
            with socket.create_connection((host, port), timeout=1):
                logger.info("Auto-detected proxy: %s", proxy)
                return proxy
        except OSError:
            continue
    return None


async def main() -> None:
    logger.info("Starting SaaS Hunter Bot...")

    await init_db()
    logger.info("Database initialized")

    started = await start_client()
    if started:
        logger.info("Telethon client connected")
    else:
        logger.warning(
            "Telethon disabled — run `python auth_telethon.py` first."
        )

    scheduler = create_scheduler()
    scheduler.start()
    logger.info("Scheduler started (scan every %d min)", settings.scan_interval_minutes)

    # Determine proxy: .env > auto-detect > direct
    proxy = settings.https_proxy or None
    if not proxy and not _can_reach_telegram():
        proxy = _detect_proxy()
        if proxy:
            logger.info("Direct connection blocked, using proxy: %s", proxy)
        else:
            logger.warning(
                "api.telegram.org unreachable and no local proxy found. "
                "Enable Cloudflare WARP or set HTTPS_PROXY in .env"
            )

    # Workaround: WARP intercepts SSL on Windows + Python 3.14 raises
    # APPLICATION_DATA_AFTER_CLOSE_NOTIFY. force_close=True prevents
    # connection reuse which triggers the error.
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    connector = aiohttp.TCPConnector(ssl=ssl_ctx, force_close=True, enable_cleanup_closed=True)

    bot_session = AiohttpSession(proxy=proxy if proxy else None)
    bot_session._connector = connector

    bot = Bot(token=settings.bot_token, session=bot_session)
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(UserRegistrationMiddleware())
    dp.include_router(main_router)

    logger.info("Bot polling started")
    try:
        allowed = dp.resolve_used_update_types()
        logger.info("Listening for update types: %s", allowed)
        await dp.start_polling(bot, allowed_updates=allowed)
    finally:
        scheduler.shutdown(wait=False)
        await stop_client()
        await bot.session.close()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
