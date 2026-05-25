from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📡 Мои каналы", callback_data="menu:channels"),
        InlineKeyboardButton(text="🔥 Топ идеи", callback_data="menu:digest"),
    )
    builder.row(
        InlineKeyboardButton(text="🔔 Алерты", callback_data="menu:alerts"),
        InlineKeyboardButton(text="⚙️ Настройки", callback_data="menu:settings"),
    )
    builder.row(InlineKeyboardButton(text="💡 Анализировать текст", callback_data="menu:analyze"))
    return builder.as_markup()


def channels_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="➕ Добавить канал", callback_data="ch:add"))
    builder.row(InlineKeyboardButton(text="📋 Список каналов", callback_data="ch:list"))
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu:main"))
    return builder.as_markup()


def opportunity_actions(opportunity_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🗺️ Blueprint", callback_data=f"opp:blueprint:{opportunity_id}"),
        InlineKeyboardButton(text="🗑️ Скрыть", callback_data=f"opp:hide:{opportunity_id}"),
    )
    return builder.as_markup()


def back_to_main() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="🏠 Главное меню", callback_data="menu:main"))
    return builder.as_markup()


def confirm_remove(username: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"ch:confirm_remove:{username}"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="ch:list"),
    )
    return builder.as_markup()
