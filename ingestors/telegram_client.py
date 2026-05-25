"""Telethon user client for reading Telegram channels.

Auth flow:
1. Run `python auth_telethon.py` ONCE interactively to create the session file.
2. After that, main.py connects automatically using the saved session.
"""

import hashlib
import logging
import os
from datetime import datetime, timezone

from config import settings

logger = logging.getLogger(__name__)

_client = None


def _session_exists() -> bool:
    return os.path.exists(f"{settings.telegram_session_name}.session")


def get_client():
    global _client
    if _client is None:
        try:
            from telethon import TelegramClient
            _client = TelegramClient(
                settings.telegram_session_name,
                settings.telegram_api_id,
                settings.telegram_api_hash,
            )
        except Exception as e:
            logger.error("Telethon init failed: %s", e)
    return _client


async def start_client() -> bool:
    """Connect using existing session. Does NOT prompt for phone."""
    if not settings.telethon_enabled:
        logger.info("Telethon disabled: TELEGRAM_API_ID not set")
        return False

    if not _session_exists():
        logger.warning(
            "No Telethon session found. Run `python auth_telethon.py` first "
            "to authorize. Telegram channel monitoring disabled."
        )
        return False

    client = get_client()
    if client is None:
        return False
    try:
        # connect() does not prompt — uses saved session file
        await client.connect()
        if not await client.is_user_authorized():
            logger.warning("Telethon session expired. Run `python auth_telethon.py` again.")
            return False
        me = await client.get_me()
        logger.info("Telethon connected as @%s", me.username or me.first_name)
        return True
    except Exception as e:
        logger.error("Telethon connect failed: %s", e)
        return False


async def stop_client() -> None:
    if _client and _client.is_connected():
        await _client.disconnect()


async def fetch_channel_posts(channel_username: str, limit: int = 20) -> list:
    client = get_client()
    if client is None or not client.is_connected():
        return []
    try:
        messages = []
        async for message in client.iter_messages(channel_username, limit=limit):
            if not message.text or len(message.text) < 30:
                continue
            messages.append(message)
        return messages
    except Exception as e:
        logger.warning("Failed to fetch @%s: %s", channel_username, e)
        return []


async def ingest_channel(channel_username: str) -> list:
    """Fetch and save new posts from a Telegram channel."""
    from db.repo import PostRepo
    from db.session import AsyncSessionFactory

    messages = await fetch_channel_posts(channel_username, limit=30)
    saved = []

    async with AsyncSessionFactory() as session:
        repo = PostRepo(session)
        for msg in messages:
            external_id = f"tg:{channel_username}:{msg.id}"
            if await repo.exists(external_id):
                continue

            content_hash = hashlib.md5(msg.text.encode()).hexdigest()
            published_at = (
                msg.date.replace(tzinfo=timezone.utc)
                if msg.date.tzinfo is None
                else msg.date
            )
            url = f"https://t.me/{channel_username.lstrip('@')}/{msg.id}"

            post = await repo.create(
                channel_username=channel_username,
                source_type="telegram",
                external_id=external_id,
                content_hash=content_hash,
                raw_text=msg.text,
                published_at=published_at,
                url=url,
            )
            saved.append(post)

    logger.info("Telegram @%s: %d new posts saved", channel_username, len(saved))
    return saved
