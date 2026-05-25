"""APScheduler tasks: scan channels, process posts, send digests, keyword alerts."""

import json
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from ai.analyzer import analyze_post
from ai.classifier import should_process
from config import settings
from db.models import User
from db.repo import AlertRepo, ChannelRepo, OpportunityRepo, PostRepo, TrendRepo, UserRepo
from db.session import AsyncSessionFactory
from ingestors import hackernews, reddit, trustmrr
from ingestors.telegram_client import ingest_channel

logger = logging.getLogger(__name__)


async def scan_all_channels() -> None:
    """Ingest posts from all active channels across all sources."""
    logger.info("Starting channel scan...")

    # Telegram channels (per-user)
    async with AsyncSessionFactory() as session:
        channels = await ChannelRepo(session).get_all_active()

    tg_channels = [ch for ch in channels if ch.source_type == "telegram"]
    for channel in tg_channels:
        try:
            await ingest_channel(channel.username)
            async with AsyncSessionFactory() as session:
                await ChannelRepo(session).update_scanned(channel.id)
        except Exception as e:
            logger.warning("Channel scan failed for %s: %s", channel.username, e)

    # HackerNews (shared source)
    try:
        await hackernews.ingest()
    except Exception as e:
        logger.warning("HN ingest failed: %s", e)

    # Reddit (shared source)
    try:
        await reddit.ingest()
    except Exception as e:
        logger.warning("Reddit ingest failed: %s", e)

    # TrustMRR — verified revenue startups (requires API key in .env)
    try:
        await trustmrr.ingest()
    except Exception as e:
        logger.warning("TrustMRR ingest failed: %s", e)

    logger.info("Channel scan complete")
    await process_unprocessed_posts()


async def process_unprocessed_posts() -> None:
    """Run AI analysis on unprocessed posts and create Opportunity records."""
    async with AsyncSessionFactory() as session:
        posts = await PostRepo(session).get_unprocessed(limit=50)

    if not posts:
        return

    logger.info("Processing %d unprocessed posts...", len(posts))

    async with AsyncSessionFactory() as session:
        users = await UserRepo(session).get_all_active()

    if not users:
        return

    passed_classifier = 0
    api_errors = 0
    created = 0

    for post in posts:
        if not should_process(post.raw_text):
            async with AsyncSessionFactory() as session:
                await PostRepo(session).mark_processed(post.id)
            continue

        passed_classifier += 1
        result = await analyze_post(post.raw_text)

        async with AsyncSessionFactory() as session:
            await PostRepo(session).mark_processed(post.id)

        if result is None:
            api_errors += 1
            continue

        if not result.has_opportunity:
            continue

        if result.opportunity_score < settings.opportunity_score_threshold:
            logger.debug(
                "Post %d score %.0f below threshold %.0f, skipping",
                post.id, result.opportunity_score, settings.opportunity_score_threshold,
            )
            continue

        tags_json = json.dumps(result.tags) if result.tags else None

        # Track trend
        for tag in result.tags[:3]:
            async with AsyncSessionFactory() as session:
                await TrendRepo(session).increment(tag, post.source_type)

        # Save opportunity for all active users who monitor this channel
        async with AsyncSessionFactory() as session:
            channels = await ChannelRepo(session).get_all_active()

        relevant_users = [
            user for user in users
            if any(ch.username == post.channel_username for ch in channels if ch.user_id == user.id)
            or post.source_type in ("hackernews", "reddit")  # shared sources for all users
        ]

        for user in relevant_users:
            async with AsyncSessionFactory() as session:
                await OpportunityRepo(session).create(
                    user_id=user.id,
                    post_id=post.id,
                    pain_score=result.pain_score,
                    pay_intent_score=result.pay_intent_score,
                    frequency_score=1.0,
                    automation_score=result.automation_score,
                    opportunity_score=result.opportunity_score,
                    niche=result.niche,
                    tags=tags_json,
                    summary=result.summary,
                )

        created += 1
        logger.info(
            "Opportunity created: score=%.0f niche=%s post_id=%d",
            result.opportunity_score, result.niche, post.id,
        )

        # Check keyword alerts
        await _check_keyword_alerts(post.raw_text, post.id, result)

    logger.info(
        "AI processing done: %d posts, %d passed classifier, %d API errors, %d opportunities created",
        len(posts), passed_classifier, api_errors, created,
    )


async def _check_keyword_alerts(text: str, post_id: int, result) -> None:
    """Notify users whose keyword alerts match this post."""
    from aiogram import Bot
    from aiogram.exceptions import TelegramForbiddenError

    async with AsyncSessionFactory() as session:
        alerts = await AlertRepo(session).get_all_active()

    text_lower = text.lower()
    matched: dict[int, list[str]] = {}
    for alert in alerts:
        if alert.keyword in text_lower:
            matched.setdefault(alert.user_id, []).append(alert.keyword)

    if not matched:
        return

    from ai.scorer import score_label
    bot = Bot(token=settings.bot_token)

    async with AsyncSessionFactory() as session:
        from sqlalchemy import select
        from db.models import Post
        res = await session.execute(select(Post).where(Post.id == post_id))
        post = res.scalar_one_or_none()

    for user_id, keywords in matched.items():
        kw_str = ", ".join(f"`{k}`" for k in keywords)
        score_lbl = score_label(result.opportunity_score)
        url = post.url if post else ""

        text_msg = (
            f"🔔 <b>Алерт: {kw_str}</b>\n\n"
            f"{score_lbl} Score: {result.opportunity_score:.0f}/100\n\n"
            f"{result.summary}\n\n"
            f"<a href='{url}'>Открыть источник</a>"
        )
        try:
            await bot.send_message(user_id, text_msg, parse_mode="HTML", disable_web_page_preview=True)
        except TelegramForbiddenError:
            pass
        except Exception as e:
            logger.warning("Alert send failed for user %d: %s", user_id, e)

    await bot.session.close()


async def send_daily_digest() -> None:
    """Send top opportunities digest to all users at configured hour."""
    from aiogram import Bot
    from aiogram.exceptions import TelegramForbiddenError
    from ai.scorer import score_label
    from sqlalchemy import select
    from db.models import Post

    logger.info("Sending daily digest...")
    bot = Bot(token=settings.bot_token)

    async with AsyncSessionFactory() as session:
        users = await UserRepo(session).get_all_active()

    for user in users:
        async with AsyncSessionFactory() as session:
            opps = await OpportunityRepo(session).get_top_for_user(user.id, limit=3)

        if not opps:
            continue

        lines = [f"🌅 <b>Дайджест за {datetime.now(timezone.utc).strftime('%d.%m.%Y')}</b>\n"]
        async with AsyncSessionFactory() as session:
            for i, opp in enumerate(opps, 1):
                res = await session.execute(select(Post).where(Post.id == opp.post_id))
                post = res.scalar_one_or_none()
                url = post.url if post else ""
                lbl = score_label(opp.opportunity_score)
                lines.append(
                    f"{i}. {lbl} {opp.opportunity_score:.0f}/100\n"
                    f"   {opp.summary[:100]}\n"
                    f"   <a href='{url}'>→ Источник</a>"
                )

        lines.append("\n/digest — полный список с кнопками")
        try:
            await bot.send_message(user.id, "\n\n".join(lines), parse_mode="HTML", disable_web_page_preview=True)
        except TelegramForbiddenError:
            pass
        except Exception as e:
            logger.warning("Digest send failed for user %d: %s", user.id, e)

    await bot.session.close()
    logger.info("Daily digest sent")


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")

    scheduler.add_job(
        scan_all_channels,
        "interval",
        minutes=settings.scan_interval_minutes,
        id="scan_channels",
        replace_existing=True,
        next_run_time=datetime.now(timezone.utc),  # run immediately on startup
    )

    scheduler.add_job(
        send_daily_digest,
        "cron",
        hour=settings.digest_hour,
        minute=0,
        id="daily_digest",
        replace_existing=True,
    )

    return scheduler
