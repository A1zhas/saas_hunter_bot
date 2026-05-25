"""Auto-discovery of relevant Telegram channels via forward graph and seed list."""

import logging

from db.repo import ChannelRepo
from db.session import AsyncSessionFactory

logger = logging.getLogger(__name__)

SEED_CHANNELS = [
    # Russian — SaaS / indie / startups
    "startupoftheday",
    "rusbase",
    "tg_saas",
    "indie_ru",
    "no_code_ru",
    # English — indie hackers / SaaS
    "indiehackers_feed",
    "producthunt_posts",
    "sideprojectshq",
    "hackersnewsfeed",
    "saasclub",
]


async def get_suggested_channels(user_id: int) -> list[str]:
    """Return seed channels not yet monitored by this user."""
    async with AsyncSessionFactory() as session:
        existing = await ChannelRepo(session).list_for_user(user_id)

    existing_names = {ch.username.lower() for ch in existing}
    return [ch for ch in SEED_CHANNELS if ch.lower() not in existing_names]


async def discover_from_forwards(channel_username: str) -> list[str]:
    """
    Discover related channels by analyzing forward sources in a channel.
    Requires active Telethon client.
    """
    try:
        from ingestors.telegram_client import get_client
        client = get_client()
        if client is None or not client.is_connected():
            return []

        forward_counts: dict[str, int] = {}
        async for message in client.iter_messages(channel_username, limit=100):
            if message.forward and message.forward.chat:
                try:
                    src = message.forward.chat.username
                    if src:
                        forward_counts[src] = forward_counts.get(src, 0) + 1
                except Exception:
                    continue

        # Return channels forwarded 2+ times as quality signal
        return [ch for ch, count in forward_counts.items() if count >= 2]

    except Exception as e:
        logger.warning("discover_from_forwards failed for %s: %s", channel_username, e)
        return []
