from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User as TGUser

from db.repo import UserRepo
from db.session import AsyncSessionFactory


class UserRegistrationMiddleware(BaseMiddleware):
    """Auto-registers users on first interaction and injects db session."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TGUser | None = data.get("event_from_user")
        if tg_user:
            async with AsyncSessionFactory() as session:
                repo = UserRepo(session)
                user = await repo.get_or_create(
                    user_id=tg_user.id,
                    username=tg_user.username,
                    full_name=tg_user.full_name,
                )
                data["db_user"] = user
                data["db_session"] = session
                return await handler(event, data)
        return await handler(event, data)
