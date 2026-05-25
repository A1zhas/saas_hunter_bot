"""TrustMRR ingestor — scrapes verified-revenue startups without API key."""

import hashlib
import logging
import re
from datetime import datetime, timezone

import aiohttp

from db.models import Post
from db.repo import PostRepo
from db.session import AsyncSessionFactory

logger = logging.getLogger(__name__)

BASE_URL = "https://trustmrr.com"
SOURCE_TYPE = "trustmrr"
CHANNEL_USERNAME = "trustmrr"

CATEGORIES = ["ai", "saas", "developer-tools", "fintech", "marketing", "productivity"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


def _extract_slugs(html: str) -> list[str]:
    """Extract unique startup slugs from category page HTML."""
    matches = re.findall(r'href=["\']?/startup/([a-z0-9\-]+)["\']?', html)
    seen = set()
    result = []
    for slug in matches:
        if slug not in seen:
            seen.add(slug)
            result.append(slug)
    return result


def _extract_mrr(text: str) -> str:
    """Extract MRR value from page text."""
    m = re.search(r'\$[\d,]+(?:\.\d+)?[kKmM]?\s*/?\s*(?:month|mo|MRR)', text, re.IGNORECASE)
    if m:
        return m.group(0)
    m = re.search(r'MRR[:\s]+\$[\d,\.kKmM]+', text, re.IGNORECASE)
    if m:
        return m.group(0)
    return ""


def _clean(text: str) -> str:
    """Remove excess whitespace and HTML artifacts."""
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'&[a-z]+;', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def _extract_description(html: str) -> str:
    """Extract first meaningful sentence from page."""
    # Look for og:description or meta description first
    m = re.search(r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']{20,300})["\']', html, re.IGNORECASE)
    if m:
        return _clean(m.group(1))
    # Fall back to first paragraph-like content
    m = re.search(r'<p[^>]*>([^<]{30,300})</p>', html)
    if m:
        return _clean(m.group(1))
    return ""


async def _fetch_page(session: aiohttp.ClientSession, url: str) -> str:
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                return await resp.text(errors="ignore")
    except Exception as e:
        logger.debug("TrustMRR fetch error for %s: %s", url, e)
    return ""


async def ingest(max_per_category: int = 10) -> list[Post]:
    """Scrape TrustMRR category pages and save new startups as posts."""
    all_slugs: dict[str, str] = {}  # slug -> category

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for category in CATEGORIES:
            html = await _fetch_page(session, f"{BASE_URL}/category/{category}")
            if not html:
                continue
            slugs = _extract_slugs(html)[:max_per_category]
            for slug in slugs:
                if slug not in all_slugs:
                    all_slugs[slug] = category
            logger.debug("TrustMRR category=%s found %d slugs", category, len(slugs))

    if not all_slugs:
        logger.warning("TrustMRR: no slugs found, site structure may have changed")
        return []

    saved: list[Post] = []

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        async with AsyncSessionFactory() as db_session:
            repo = PostRepo(db_session)

            for slug, category in all_slugs.items():
                external_id = f"trustmrr:{slug}"
                if await repo.exists(external_id):
                    continue

                html = await _fetch_page(session, f"{BASE_URL}/startup/{slug}")
                if not html:
                    continue

                description = _extract_description(html)
                mrr_str = _extract_mrr(_clean(html[:5000]))
                name = slug.replace("-", " ").title()

                # Try to extract actual name from title tag
                m = re.search(r'<title>([^<|–\-]{2,60})', html)
                if m:
                    name = _clean(m.group(1)).split("|")[0].split("–")[0].strip()

                if not description:
                    continue

                text = (
                    f"Startup: {name}\n"
                    f"Category: {category}\n"
                    f"Revenue: {mrr_str or 'verified MRR on TrustMRR'}\n"
                    f"Description: {description}\n"
                    f"Source: TrustMRR verified revenue database — real paying customers confirmed."
                )

                content_hash = hashlib.md5(text.encode()).hexdigest()
                url = f"{BASE_URL}/startup/{slug}"

                post = await repo.create(
                    channel_username=CHANNEL_USERNAME,
                    source_type=SOURCE_TYPE,
                    external_id=external_id,
                    content_hash=content_hash,
                    raw_text=text,
                    published_at=datetime.now(timezone.utc),
                    url=url,
                )
                saved.append(post)

    logger.info("TrustMRR: saved %d new startups", len(saved))
    return saved
