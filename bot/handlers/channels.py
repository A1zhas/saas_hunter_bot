import asyncio

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery

from bot.keyboards import channels_menu, back_to_main, confirm_remove
from db.models import User
from db.repo import ChannelRepo, FREE_CHANNEL_LIMIT
from db.session import AsyncSessionFactory

router = Router()


class AddChannelState(StatesGroup):
    waiting_for_username = State()


def _fmt_channels(channels: list) -> str:
    if not channels:
        return "У тебя пока нет мониторируемых каналов."
    lines = []
    for ch in channels:
        name = ch.display_name or ch.username
        src_icon = {"telegram": "📡", "reddit": "🟠", "hackernews": "🟡"}.get(ch.source_type, "📡")
        lines.append(f"{src_icon} {name} — ⭐ {ch.authority_score:.0f}/10")
    return "\n".join(lines)


@router.message(Command("channels"))
@router.callback_query(lambda c: c.data in ("menu:channels", "ch:list"))
async def show_channels(event: Message | CallbackQuery, db_user: User) -> None:
    async with AsyncSessionFactory() as session:
        repo = ChannelRepo(session)
        channels = await repo.list_for_user(db_user.id)
        count = len(channels)
        limit = "∞" if db_user.subscription_tier != "free" else str(FREE_CHANNEL_LIMIT)
        text = (
            f"📡 <b>Мониторируемые каналы</b> ({count}/{limit})\n\n"
            + _fmt_channels(channels)
        )

    markup = channels_menu()
    if isinstance(event, CallbackQuery):
        try:
            await event.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
        except Exception:
            pass
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=markup)


@router.message(Command("add_channel"))
async def cmd_add_channel(message: Message, db_user: User, state: FSMContext) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) > 1:
        await _do_add_channel(message, db_user, parts[1].strip())
    else:
        await message.answer("Введи username канала (например <code>@indiehackers</code>):", parse_mode="HTML")
        await state.set_state(AddChannelState.waiting_for_username)


@router.callback_query(lambda c: c.data == "ch:add")
async def cb_add_channel(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.message.edit_text(
        "Введи username канала (например <code>@indiehackers</code>):", parse_mode="HTML"
    )
    await state.set_state(AddChannelState.waiting_for_username)
    await callback.answer()


@router.message(AddChannelState.waiting_for_username)
async def process_channel_username(message: Message, db_user: User, state: FSMContext) -> None:
    await state.clear()
    await _do_add_channel(message, db_user, message.text.strip())


async def _do_add_channel(message: Message, db_user: User, raw: str) -> None:
    username = raw.lstrip("@").lower()
    if not username:
        await message.answer("Неверный формат. Пример: @indiehackers")
        return

    async with AsyncSessionFactory() as session:
        repo = ChannelRepo(session)

        if db_user.subscription_tier == "free":
            count = await repo.count_for_user(db_user.id)
            if count >= FREE_CHANNEL_LIMIT:
                await message.answer(
                    f"⚠️ Free тариф — максимум {FREE_CHANNEL_LIMIT} канала.\n"
                    "Для безлимита: /subscribe",
                    reply_markup=back_to_main(),
                )
                return

        channel, created = await repo.add(db_user.id, username)

    if created:
        await message.answer(
            f"✅ Канал <b>@{username}</b> добавлен в мониторинг.\n"
            "Первый скан через ~30 минут или запусти /digest сейчас.",
            parse_mode="HTML",
            reply_markup=channels_menu(),
        )
    else:
        await message.answer(f"ℹ️ Канал @{username} уже в списке.", reply_markup=channels_menu())


@router.callback_query(F.data.startswith("ch:remove:"))
async def cb_remove_channel(callback: CallbackQuery) -> None:
    username = callback.data.split(":", 2)[2]
    await callback.message.edit_text(
        f"Удалить @{username} из мониторинга?",
        reply_markup=confirm_remove(username),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("ch:confirm_remove:"))
async def cb_confirm_remove(callback: CallbackQuery, db_user: User) -> None:
    username = callback.data.split(":", 2)[2]
    async with AsyncSessionFactory() as session:
        removed = await ChannelRepo(session).remove(db_user.id, username)

    if removed:
        await callback.message.edit_text(f"🗑️ @{username} удалён.", reply_markup=channels_menu())
    else:
        await callback.message.edit_text("Канал не найден.", reply_markup=channels_menu())
    await callback.answer()
