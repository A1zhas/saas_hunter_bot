import logging

from aiogram import Router
from aiogram.types import ErrorEvent

from bot.handlers.start import router as start_router
from bot.handlers.channels import router as channels_router
from bot.handlers.opportunities import router as opportunities_router
from bot.handlers.alerts import router as alerts_router

logger = logging.getLogger(__name__)

main_router = Router()
main_router.include_router(start_router)
main_router.include_router(channels_router)
main_router.include_router(opportunities_router)
main_router.include_router(alerts_router)


@main_router.errors()
async def global_error_handler(event: ErrorEvent) -> None:
    err = str(event.exception)
    # Stale callback queries — normal when bot restarts
    if "query is too old" in err or "message is not modified" in err:
        return
    logger.error("Unhandled error: %s", event.exception, exc_info=event.exception)
