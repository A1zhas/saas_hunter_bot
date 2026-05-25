"""Opportunity Score Engine — composite formula for ranking business opportunities."""

from dataclasses import dataclass


@dataclass
class OpportunitySignals:
    pain_score: float        # 0-10: pain intensity
    pay_intent_score: float  # 0-10: willingness to pay
    frequency_score: float   # 0-10: topic trend velocity
    automation_score: float  # 0-10: can it be automated?
    authority_score: float   # 0-10: source channel authority


def calculate_opportunity_score(signals: OpportunitySignals) -> float:
    """
    Weighted composite score (0-100).

    Weights reflect: pay intent > pain > automation > frequency > source.
    Pay intent carries highest weight — a user explicitly willing to pay
    is a stronger signal than someone just complaining.
    """
    raw = (
        signals.pay_intent_score * 3.5
        + signals.pain_score * 2.5
        + signals.automation_score * 2.0
        + signals.frequency_score * 1.5
        + signals.authority_score * 0.5
    )
    # raw max = 35 + 25 + 20 + 15 + 5 = 100
    return round(min(100.0, max(0.0, raw)), 1)


def score_label(score: float) -> str:
    if score >= 80:
        return "🔥 ULTRA HIGH"
    if score >= 65:
        return "⚡ HIGH"
    if score >= 45:
        return "📈 MEDIUM"
    return "🔍 LOW"


def trend_label(velocity: float) -> str:
    """velocity = current_week / prev_week mention ratio."""
    if velocity >= 3.0:
        return "🚀 VIRAL"
    if velocity >= 1.5:
        return "📈 RISING"
    if velocity >= 0.8:
        return "➡️ STABLE"
    return "📉 DECLINING"
