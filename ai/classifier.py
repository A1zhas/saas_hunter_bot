"""Fast keyword-based pre-filter to avoid expensive Claude calls on irrelevant posts."""

PAIN_KEYWORDS: list[str] = [
    # Russian
    "устал", "надоело", "проблема", "боль", "сложно", "трудно", "невозможно",
    "нет нормального", "вручную", "постоянно", "каждый раз", "задолбало",
    "неудобно", "хочу автоматизировать", "нет инструмента", "ищу решение",
    "кто делает", "есть ли что-то", "нет ничего нормального",
    # English
    "tired of", "hate when", "struggle with", "manually", "pain point",
    "wish there was", "why isn't there", "nobody does", "frustrating",
    "waste time", "tedious", "annoying", "no good tool", "looking for",
    "does anyone know", "is there a way", "how do you automate",
]

PAY_INTENT_KEYWORDS: list[str] = [
    # Russian
    "заплачу", "готов платить", "куплю подписку", "ищу сервис", "платный",
    "сколько стоит", "за деньги", "коммерческое", "b2b", "enterprise",
    # English
    "pay for", "willing to pay", "buy a", "looking for a tool that",
    "would pay", "subscription", "pricing", "how much does",
    "commercial license", "paid solution",
]

NOISE_KEYWORDS: list[str] = [
    "реклама", "промокод", "скидка", "подписывайтесь", "розыгрыш",
    "giveaway", "promo", "discount", "subscribe", "follow us",
    "check out", "our product", "we built", "we launched",
]

MIN_TEXT_LENGTH = 50


def should_process(text: str) -> bool:
    """Returns True if this post is worth sending to Claude for deep analysis."""
    if len(text) < MIN_TEXT_LENGTH:
        return False

    text_lower = text.lower()

    if any(noise in text_lower for noise in NOISE_KEYWORDS):
        return False

    has_pain = any(kw in text_lower for kw in PAIN_KEYWORDS)
    has_pay = any(kw in text_lower for kw in PAY_INTENT_KEYWORDS)

    return has_pain or has_pay


def quick_pain_score(text: str) -> float:
    """Fast keyword-based pain estimate (0-10) for pre-filtering."""
    text_lower = text.lower()
    hits = sum(1 for kw in PAIN_KEYWORDS if kw in text_lower)
    return min(10.0, hits * 2.0)


def quick_pay_score(text: str) -> float:
    """Fast keyword-based pay intent estimate (0-10) for pre-filtering."""
    text_lower = text.lower()
    hits = sum(1 for kw in PAY_INTENT_KEYWORDS if kw in text_lower)
    return min(10.0, hits * 3.0)
