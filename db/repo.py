from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Channel, KeywordAlert, Opportunity, Post, TopicTrend, User

FREE_CHANNEL_LIMIT = 3


class UserRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create(self, user_id: int, username: Optional[str], full_name: str) -> User:
        result = await self.session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(id=user_id, username=username, full_name=full_name)
            self.session.add(user)
            await self.session.commit()
        return user

    async def get(self, user_id: int) -> Optional[User]:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_all_active(self) -> list[User]:
        result = await self.session.execute(select(User).where(User.is_active == True))
        return list(result.scalars().all())


class ChannelRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, user_id: int, username: str, display_name: Optional[str] = None, source_type: str = "telegram") -> tuple[Channel, bool]:
        existing = await self.session.execute(
            select(Channel).where(and_(Channel.user_id == user_id, Channel.username == username))
        )
        channel = existing.scalar_one_or_none()
        if channel:
            if not channel.is_active:
                channel.is_active = True
                await self.session.commit()
            return channel, False

        channel = Channel(user_id=user_id, username=username, display_name=display_name, source_type=source_type)
        self.session.add(channel)
        await self.session.commit()
        return channel, True

    async def remove(self, user_id: int, username: str) -> bool:
        result = await self.session.execute(
            select(Channel).where(and_(Channel.user_id == user_id, Channel.username == username))
        )
        channel = result.scalar_one_or_none()
        if not channel:
            return False
        channel.is_active = False
        await self.session.commit()
        return True

    async def list_for_user(self, user_id: int) -> list[Channel]:
        result = await self.session.execute(
            select(Channel).where(and_(Channel.user_id == user_id, Channel.is_active == True))
        )
        return list(result.scalars().all())

    async def count_for_user(self, user_id: int) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(Channel).where(
                and_(Channel.user_id == user_id, Channel.is_active == True)
            )
        )
        return result.scalar_one()

    async def get_all_active(self) -> list[Channel]:
        result = await self.session.execute(select(Channel).where(Channel.is_active == True))
        return list(result.scalars().all())

    async def update_scanned(self, channel_id: int) -> None:
        await self.session.execute(
            update(Channel).where(Channel.id == channel_id).values(last_scanned_at=datetime.now(timezone.utc))
        )
        await self.session.commit()


class PostRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def exists(self, external_id: str) -> bool:
        result = await self.session.execute(select(Post.id).where(Post.external_id == external_id))
        return result.scalar_one_or_none() is not None

    async def create(self, channel_username: str, source_type: str, external_id: str,
                     content_hash: str, raw_text: str, published_at: datetime, url: Optional[str] = None) -> Post:
        post = Post(
            channel_username=channel_username, source_type=source_type,
            external_id=external_id, content_hash=content_hash,
            raw_text=raw_text, published_at=published_at, url=url,
        )
        self.session.add(post)
        await self.session.commit()
        return post

    async def mark_processed(self, post_id: int) -> None:
        await self.session.execute(update(Post).where(Post.id == post_id).values(processed=True))
        await self.session.commit()

    async def get_unprocessed(self, limit: int = 50) -> list[Post]:
        result = await self.session.execute(
            select(Post).where(Post.processed == False).order_by(Post.published_at.desc()).limit(limit)
        )
        return list(result.scalars().all())


class OpportunityRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user_id: int, post_id: int, pain_score: float, pay_intent_score: float,
                     frequency_score: float, automation_score: float, opportunity_score: float,
                     niche: Optional[str], tags: Optional[str], summary: str) -> Opportunity:
        opp = Opportunity(
            user_id=user_id, post_id=post_id,
            pain_score=pain_score, pay_intent_score=pay_intent_score,
            frequency_score=frequency_score, automation_score=automation_score,
            opportunity_score=opportunity_score, niche=niche, tags=tags, summary=summary,
        )
        self.session.add(opp)
        await self.session.commit()
        return opp

    async def get_top_for_user(self, user_id: int, limit: int = 5) -> list[Opportunity]:
        result = await self.session.execute(
            select(Opportunity)
            .where(and_(Opportunity.user_id == user_id))
            .order_by(Opportunity.opportunity_score.desc(), Opportunity.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_unnotified_for_user(self, user_id: int) -> list[Opportunity]:
        result = await self.session.execute(
            select(Opportunity)
            .where(and_(Opportunity.user_id == user_id, Opportunity.is_notified == False))
            .order_by(Opportunity.opportunity_score.desc())
        )
        return list(result.scalars().all())

    async def mark_notified(self, opportunity_id: int) -> None:
        await self.session.execute(
            update(Opportunity).where(Opportunity.id == opportunity_id).values(is_notified=True)
        )
        await self.session.commit()

    async def get_with_post(self, opportunity_id: int) -> Optional[tuple[Opportunity, Post]]:
        result = await self.session.execute(
            select(Opportunity, Post)
            .join(Post, Opportunity.post_id == Post.id)
            .where(Opportunity.id == opportunity_id)
        )
        row = result.one_or_none()
        return (row[0], row[1]) if row else None


class AlertRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, user_id: int, keyword: str) -> tuple[KeywordAlert, bool]:
        result = await self.session.execute(
            select(KeywordAlert).where(and_(KeywordAlert.user_id == user_id, KeywordAlert.keyword == keyword.lower()))
        )
        alert = result.scalar_one_or_none()
        if alert:
            return alert, False
        alert = KeywordAlert(user_id=user_id, keyword=keyword.lower())
        self.session.add(alert)
        await self.session.commit()
        return alert, True

    async def remove(self, user_id: int, keyword: str) -> bool:
        result = await self.session.execute(
            select(KeywordAlert).where(and_(KeywordAlert.user_id == user_id, KeywordAlert.keyword == keyword.lower()))
        )
        alert = result.scalar_one_or_none()
        if not alert:
            return False
        await self.session.delete(alert)
        await self.session.commit()
        return True

    async def list_for_user(self, user_id: int) -> list[KeywordAlert]:
        result = await self.session.execute(
            select(KeywordAlert).where(and_(KeywordAlert.user_id == user_id, KeywordAlert.is_active == True))
        )
        return list(result.scalars().all())

    async def get_all_active(self) -> list[KeywordAlert]:
        result = await self.session.execute(select(KeywordAlert).where(KeywordAlert.is_active == True))
        return list(result.scalars().all())


class TrendRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def increment(self, topic: str, source_type: str) -> None:
        now = datetime.now(timezone.utc)
        week = now.isocalendar().week
        year = now.year
        result = await self.session.execute(
            select(TopicTrend).where(
                and_(TopicTrend.topic == topic, TopicTrend.week_number == week, TopicTrend.year == year)
            )
        )
        trend = result.scalar_one_or_none()
        if trend:
            trend.mention_count += 1
        else:
            trend = TopicTrend(topic=topic, week_number=week, year=year, mention_count=1, source_types=source_type)
            self.session.add(trend)
        await self.session.commit()

    async def get_velocity(self, topic: str) -> float:
        """Returns growth ratio: current_week / prev_week mentions."""
        now = datetime.now(timezone.utc)
        week = now.isocalendar().week
        year = now.year
        prev_week = week - 1 if week > 1 else 52
        prev_year = year if week > 1 else year - 1

        cur = await self.session.execute(
            select(func.sum(TopicTrend.mention_count)).where(
                and_(TopicTrend.topic == topic, TopicTrend.week_number == week, TopicTrend.year == year)
            )
        )
        prev = await self.session.execute(
            select(func.sum(TopicTrend.mention_count)).where(
                and_(TopicTrend.topic == topic, TopicTrend.week_number == prev_week, TopicTrend.year == prev_year)
            )
        )
        cur_count = cur.scalar_one_or_none() or 0
        prev_count = prev.scalar_one_or_none() or 1
        return cur_count / prev_count
