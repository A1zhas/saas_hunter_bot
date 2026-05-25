from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.keyboards import back_to_main
from db.models import User
from db.repo import AlertRepo
from db.session import AsyncSessionFactory

router = Router()


@router.message(Command("alerts"))
@router.message(lambda m: m.text and m.text.startswith("/alerts"))
async def cmd_alerts(message: Message, db_user: User) -> None:
    async with AsyncSessionFactory() as session:
        alerts = await AlertRepo(session).list_for_user(db_user.id)

    if not alerts:
        await message.answer(
            "🔕 У тебя нет активных алертов.\n\nДобавь: /alert_add <ключевое_слово>",
            reply_markup=back_to_main(),
        )
        return

    lines = [f"🔔 <b>Твои алерты ({len(alerts)}):</b>\n"]
    for a in alerts:
        lines.append(f"  • <code>{a.keyword}</code>")
    lines.append("\nУдалить: /alert_remove <слово>")

    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=back_to_main())


@router.message(Command("alert_add"))
async def cmd_alert_add(message: Message, db_user: User) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /alert_add <ключевое_слово>")
        return

    keyword = parts[1].strip().lower()
    if len(keyword) < 2:
        await message.answer("Слишком короткое ключевое слово.")
        return

    async with AsyncSessionFactory() as session:
        alert, created = await AlertRepo(session).add(db_user.id, keyword)

    if created:
        await message.answer(
            f"✅ Алерт <code>{keyword}</code> добавлен.\n"
            "Буду уведомлять как только встречу это слово в постах.",
            parse_mode="HTML",
        )
    else:
        await message.answer(f"ℹ️ Алерт <code>{keyword}</code> уже существует.", parse_mode="HTML")


@router.message(Command("alert_remove"))
async def cmd_alert_remove(message: Message, db_user: User) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /alert_remove <ключевое_слово>")
        return

    keyword = parts[1].strip().lower()
    async with AsyncSessionFactory() as session:
        removed = await AlertRepo(session).remove(db_user.id, keyword)

    if removed:
        await message.answer(f"🗑️ Алерт <code>{keyword}</code> удалён.", parse_mode="HTML")
    else:
        await message.answer(f"Алерт <code>{keyword}</code> не найден.", parse_mode="HTML")
