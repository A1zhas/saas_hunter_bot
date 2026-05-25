from aiogram import Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery

from bot.keyboards import main_menu, back_to_main
from db.models import User

router = Router()

WELCOME = """\
👋 Привет, {name}!

Я <b>SaaS Hunter</b> — нахожу монетизируемые боли и возможности в Telegram-каналах, Reddit и HackerNews.

<b>Что умею:</b>
• 📡 Мониторю указанные тобой каналы
• 🧠 Анализирую посты с помощью AI: ищу pain points и сигналы готовности платить
• 🔥 Оцениваю каждую идею по шкале 0-100 (Opportunity Score)
• 🗺️ Генерирую SaaS Blueprint: стек, цена, ICP, GTM за 30 сек
• 🔔 Алертю когда встречаю твои ключевые слова

<b>Тарифы:</b>
• Free — до 3 каналов, ежедневный дайджест
• Pro $15/мес — безлимит + Blueprint + Reddit/HN + алерты

Начнём?
"""

HELP = """\
<b>Команды:</b>

/add_channel @username — добавить Telegram канал
/channels — список мониторируемых каналов
/digest — топ-5 идей за сегодня
/ideas — все найденные возможности
/score &lt;текст&gt; — проанализировать любой текст
/alert_add &lt;слово&gt; — добавить ключевое слово
/alerts — мои алерты
/help — эта справка
"""


@router.message(CommandStart())
async def cmd_start(message: Message, db_user: User) -> None:
    await message.answer(
        WELCOME.format(name=db_user.full_name),
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP, parse_mode="HTML", reply_markup=back_to_main())


@router.callback_query(lambda c: c.data == "menu:main")
async def cb_main_menu(callback: CallbackQuery, db_user: User) -> None:
    try:
        await callback.message.edit_text(
            WELCOME.format(name=db_user.full_name),
            parse_mode="HTML",
            reply_markup=main_menu(),
        )
    except Exception:
        pass
    await callback.answer()


@router.callback_query(lambda c: c.data == "menu:settings")
async def cb_settings(callback: CallbackQuery, db_user: User) -> None:
    tier_labels = {"free": "🆓 Free", "pro": "⚡ Pro", "team": "👥 Team"}
    text = (
        f"⚙️ <b>Настройки</b>\n\n"
        f"Тариф: {tier_labels.get(db_user.subscription_tier, db_user.subscription_tier)}\n"
        f"ID: <code>{db_user.id}</code>\n\n"
        f"Для апгрейда на Pro напиши /subscribe"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_to_main())
    await callback.answer()
