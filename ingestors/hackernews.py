"""HackerNews API ingestor — monitors Ask HN and Show HN for opportunity signals."""

import hashlib
import logging
from datetime import datetime, timezone

import aiohttp

from db.models import Post
from db.repo import PostRepo
from db.session import AsyncSessionFactory

logger = logging.getLogger(__name__)

HN_API = "https://hacker-news.firebaseio.com/v0"
HN_CHANNEL = "hackernews"
OPPORTUNITY_PATTERNS = [
    "ask hn", "is there a", "looking for", "does anyone know",
    "wish there was", "why isn't there", "how do you", "what do you use for",
    "frustrated with", "tired of", "pain point",
]


async def fetch_new_stories(limit: int = 30) -> list[dict]:
    async with aiohttp.ClientSession() as session:
        async with session.get(f"{HN_API}/newstories.json", timeout=aiohttp.ClientTimeout(total=10)) as resp:
            ids = await resp.json()

    stories = []
    async with aiohttp.ClientSession() as session:
        for story_id in ids[:limit]:
            try:
                async with session.get(
                    f"{HN_API}/item/{story_id}.json",
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as resp:
                    item = await resp.json()
                    if item and item.get("type") == "story":
                        stories.append(item)
            except Exception:
                continue
    return stories


def _is_opportunity_post(title: str, text: str = "") -> bool:
    combined = (title + " " + text).lower()
    return any(p in combined for p in OPPORTUNITY_PATTERNS)


async def ingest(channel_username: str = HN_CHANNEL) -> list[Post]:
    """Fetch recent HN stories and save opportunity-relevant ones."""
    saved: list[Post] = []
    try:
        stories = await fetch_new_stories(limit=50)
    except Exception as e:
        logger.warning("HN fetch failed: %s", e)
        return saved

    async with AsyncSessionFactory() as session:
        repo = PostRepo(session)
        for story in stories:
            title = story.get("title", "")
            body = story.get("text", "") or ""
            combined = f"{title}\n{body}".strip()

            if not _is_opportunity_post(title, body):
                continue

            external_id = f"hn:{story['id']}"
            if await repo.exists(external_id):
                continue

            content_hash = hashlib.md5(combined.encode()).hexdigest()
            url = story.get("url") or f"https://news.ycombinator.com/item?id={story['id']}"
            published_at = datetime.fromtimestamp(story.get("time", 0), tz=timezone.utc)

            post = await repo.create(
                channel_username=HN_CHANNEL,
                source_type="hackernews",
                external_id=external_id,
                content_hash=content_hash,
                raw_text=combined,
                published_at=published_at,
                url=url,
            )
            saved.append(post)
            logger.info("HN post saved: %s", title[:60])

    return saved
