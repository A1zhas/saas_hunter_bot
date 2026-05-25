import json

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery

from ai.analyzer import analyze_post, generate_blueprint
from ai.classifier import should_process
from ai.scorer import score_label, trend_label
from bot.keyboards import opportunity_actions, back_to_main, main_menu
from config import settings
from db.models import User
from db.repo import OpportunityRepo, PostRepo, TrendRepo
from db.session import AsyncSessionFactory

router = Router()


def _format_opportunity(opp, post) -> str:
    tags_str = ""
    if opp.tags:
        try:
            tags = json.loads(opp.tags)
            tags_str = " ".join(f"#{t}" for t in tags[:5])
        except (json.JSONDecodeError, TypeError):
            tags_str = opp.tags

    score_lbl = score_label(opp.opportunity_score)
    source_url = post.url or f"t.me/{post.channel_username}"

    return (
        f"{score_lbl} <b>{opp.opportunity_score:.0f}/100</b>\n\n"
        f"📝 {opp.summary}\n\n"
        f"💊 Боль: {opp.pain_score:.1f}/10 | 💰 Pay intent: {opp.pay_intent_score:.1f}/10\n"
        f"🏷 Ниша: {opp.niche or '—'} {tags_str}\n"
        f"🔗 <a href='{source_url}'>Источник</a>"
    )


@router.message(Command("scan"))
async def cmd_scan(message: Message, db_user: User) -> None:
    """Manually trigger a channel scan + AI processing."""
    from scheduler.tasks import scan_all_channels
    msg = await message.answer("🔍 Запускаю сканирование каналов...")
    try:
        await scan_all_channels()
        await msg.edit_text("✅ Сканирование завершено. Проверь /digest для результатов.")
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка при сканировании: {e}")


@router.message(Command("digest"))
@router.callback_query(lambda c: c.data == "menu:digest")
async def cmd_digest(event: Message | CallbackQuery, db_user: User) -> None:
    async with AsyncSessionFactory() as session:
        repo = OpportunityRepo(session)
        opps = await repo.get_top_for_user(db_user.id, limit=5)

    if not opps:
        text = (
            "📭 Пока нет найденных возможностей.\n\n"
            "Добавь каналы через /add_channel, и через ~30 минут появятся первые результаты."
        )
        if isinstance(event, CallbackQuery):
            await event.message.edit_text(text, reply_markup=back_to_main())
            await event.answer()
        else:
            await event.answer(text, reply_markup=back_to_main())
        return

    header = f"🔥 <b>Топ {len(opps)} возможностей</b>\n\n"
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(header, parse_mode="HTML")
        await event.answer()
        msg = event.message
    else:
        msg = await event.answer(header, parse_mode="HTML")

    async with AsyncSessionFactory() as session:
        post_repo = PostRepo(session)
        for opp in opps:
            # load post manually (lazy)
            from sqlalchemy import select
            from db.models import Post
            result = await session.execute(select(Post).where(Post.id == opp.post_id))
            post = result.scalar_one_or_none()
            if not post:
                continue
            text = _format_opportunity(opp, post)
            await msg.answer(
                text,
                parse_mode="HTML",
                reply_markup=opportunity_actions(opp.id),
                disable_web_page_preview=True,
            )


@router.message(Command("score"))
@router.callback_query(lambda c: c.data == "menu:analyze")
async def cmd_score(event: Message | CallbackQuery, db_user: User) -> None:
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(
            "Отправь мне любой текст, и я оценю его как бизнес-возможность.\n\n"
            "Просто напиши или вставь пост из канала:",
            reply_markup=back_to_main(),
        )
        await event.answer()
        return

    parts = event.text.split(maxsplit=1)
    if len(parts) < 2:
        await event.answer("Использование: /score <текст для анализа>")
        return

    text = parts[1].strip()
    if not should_process(text):
        await event.answer(
            "🔍 Быстрый фильтр: в тексте не найдено сигналов боли или готовности платить.\n"
            "Попробуй текст с явной проблемой или запросом."
        )
        return

    msg = await event.answer("🧠 Анализирую...")
    result = await analyze_post(text)
    if not result:
        await msg.edit_text("❌ Ошибка AI-анализа. Попробуй позже.")
        return

    score_lbl = score_label(result.opportunity_score)
    tags_str = " ".join(f"#{t}" for t in result.tags[:5]) if result.tags else "—"

    response = (
        f"{score_lbl} <b>Opportunity Score: {result.opportunity_score:.0f}/100</b>\n\n"
        f"📝 {result.summary}\n\n"
        f"<b>Детали:</b>\n"
        f"💊 Боль: {result.pain_score:.1f}/10\n"
        f"💰 Pay intent: {result.pay_intent_score:.1f}/10\n"
        f"⚙️ Автоматизируемость: {result.automation_score:.1f}/10\n"
        f"🏷 Ниша: {result.niche}\n"
        f"🏷 Теги: {tags_str}"
    )
    if result.pay_signals:
        response += f"\n\n💬 Сигнал платежа: <i>{result.pay_signals}</i>"

    await msg.edit_text(response, parse_mode="HTML", reply_markup=back_to_main())


@router.callback_query(F.data.startswith("opp:blueprint:"))
async def cb_blueprint(callback: CallbackQuery, db_user: User) -> None:
    if db_user.subscription_tier == "free":
        await callback.answer(
            "🔒 Blueprint доступен только на Pro тарифе. /subscribe", show_alert=True
        )
        return

    opp_id = int(callback.data.split(":")[2])
    await callback.message.answer("🗺️ Генерирую SaaS Blueprint...")
    await callback.answer()

    async with AsyncSessionFactory() as session:
        repo = OpportunityRepo(session)
        row = await repo.get_with_post(opp_id)

    if not row:
        await callback.message.answer("Возможность не найдена.")
        return

    opp, post = row
    blueprint = await generate_blueprint(opp.summary, post.raw_text)
    if not blueprint:
        await callback.message.answer("❌ Ошибка генерации Blueprint. Попробуй позже.")
        return

    mvp = "\n".join(f"  • {f}" for f in blueprint.get("mvp_features", []))
    gtm = "\n".join(f"  {i+1}. {c}" for i, c in enumerate(blueprint.get("gtm", [])))
    risks = "\n".join(f"  ⚠️ {r}" for r in blueprint.get("risks", []))
    stack = blueprint.get("tech_stack", {})
    pricing = blueprint.get("pricing", {})

    text = (
        f"🗺️ <b>SaaS Blueprint</b>\n\n"
        f"<b>{blueprint.get('product_name', '—')}</b>\n"
        f"<i>{blueprint.get('tagline', '')}</i>\n\n"
        f"👤 <b>ICP:</b> {blueprint.get('icp', '—')}\n\n"
        f"🛠 <b>MVP фичи:</b>\n{mvp}\n\n"
        f"⚙️ <b>Стек:</b>\n"
        f"  Backend: {stack.get('backend', '—')}\n"
        f"  Frontend: {stack.get('frontend', '—')}\n"
        f"  Payments: {stack.get('payments', '—')}\n"
        f"  Hosting: {stack.get('hosting', '—')}\n\n"
        f"💰 <b>Цена:</b> {pricing.get('paid_plan', '—')}\n"
        f"  Free: {pricing.get('free_tier', '—')}\n\n"
        f"⏱ <b>MVP за:</b> {blueprint.get('days_to_mvp', '?')} дней\n\n"
        f"🚀 <b>Первые 10 клиентов:</b>\n{gtm}\n\n"
        f"✅ <b>Быстрая валидация:</b> {blueprint.get('validation_step', '—')}\n\n"
        f"<b>Риски:</b>\n{risks}"
    )
    await callback.message.answer(text, parse_mode="HTML", reply_markup=back_to_main())


@router.callback_query(F.data.startswith("opp:hide:"))
async def cb_hide_opportunity(callback: CallbackQuery) -> None:
    opp_id = int(callback.data.split(":")[2])
    async with AsyncSessionFactory() as session:
        await OpportunityRepo(session).mark_notified(opp_id)
    await callback.message.delete()
    await callback.answer("Скрыто")
