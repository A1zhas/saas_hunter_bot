"""Reddit ingestor — monitors high-signal subreddits for SaaS opportunities."""

import hashlib
import logging
from datetime import datetime, timezone

import aiohttp

from db.models import Post
from db.repo import PostRepo
from db.session import AsyncSessionFactory

logger = logging.getLogger(__name__)

REDDIT_SUBREDDITS = [
    "SaaS", "Entrepreneur", "smallbusiness", "freelance",
    "webdev", "indiehackers", "startups",
]
REDDIT_CHANNEL_PREFIX = "reddit"
HEADERS = {"User-Agent": "SaasHunterBot/1.0"}


async def fetch_subreddit_posts(subreddit: str, limit: int = 25) -> list[dict]:
    url = f"https://www.reddit.com/r/{subreddit}/new.json?limit={limit}"
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []
            data = await resp.json()
            return data.get("data", {}).get("children", [])


async def ingest(subreddits: list[str] | None = None) -> list[Post]:
    targets = subreddits or REDDIT_SUBREDDITS
    saved: list[Post] = []

    for sub in targets:
        try:
            children = await fetch_subreddit_posts(sub)
        except Exception as e:
            logger.warning("Reddit fetch failed for r/%s: %s", sub, e)
            continue

        async with AsyncSessionFactory() as session:
            repo = PostRepo(session)
            for child in children:
                post_data = child.get("data", {})
                title = post_data.get("title", "")
                selftext = post_data.get("selftext", "") or ""
                combined = f"{title}\n{selftext}".strip()

                if len(combined) < 50:
                    continue

                external_id = f"reddit:{post_data['id']}"
                if await repo.exists(external_id):
                    continue

                content_hash = hashlib.md5(combined.encode()).hexdigest()
                url = f"https://reddit.com{post_data.get('permalink', '')}"
                published_at = datetime.fromtimestamp(
                    post_data.get("created_utc", 0), tz=timezone.utc
                )

                post = await repo.create(
                    channel_username=f"reddit/r/{sub}",
                    source_type="reddit",
                    external_id=external_id,
                    content_hash=content_hash,
                    raw_text=combined,
                    published_at=published_at,
                    url=url,
                )
                saved.append(post)

    logger.info("Reddit: saved %d new posts", len(saved))
    return saved
