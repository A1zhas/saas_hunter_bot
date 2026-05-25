"""Claude-powered deep opportunity analysis with prompt caching."""

import json
import logging
from typing import Any

import anthropic

from ai.prompts import ANALYZER_V1, BLUEPRINT_V1
from ai.scorer import OpportunitySignals, calculate_opportunity_score
from config import settings

logger = logging.getLogger(__name__)

_client_kwargs: dict = {"api_key": settings.anthropic_api_key}
if settings.https_proxy:
    import httpx
    _client_kwargs["http_client"] = httpx.AsyncClient(
        proxy=settings.https_proxy,
        verify=False,
    )

_client = anthropic.AsyncAnthropic(**_client_kwargs)


class AnalysisResult:
    __slots__ = (
        "has_opportunity", "pain_score", "pay_intent_score", "automation_score",
        "niche", "tags", "summary", "pain_description", "pay_signals", "opportunity_score",
    )

    def __init__(self, data: dict[str, Any], opportunity_score: float) -> None:
        self.has_opportunity: bool = data.get("has_opportunity", False)
        self.pain_score: float = float(data.get("pain_score", 0))
        self.pay_intent_score: float = float(data.get("pay_intent_score", 0))
        self.automation_score: float = float(data.get("automation_score", 0))
        self.niche: str = data.get("niche", "Other")
        self.tags: list[str] = data.get("tags", [])
        self.summary: str = data.get("summary", "")
        self.pain_description: str = data.get("pain_description", "")
        self.pay_signals: str = data.get("pay_signals", "")
        self.opportunity_score: float = opportunity_score


def _extract_json(raw: str) -> dict:
    """Parse JSON from Claude response, handling markdown code fences."""
    raw = raw.strip()
    if not raw:
        raise ValueError("empty response from Claude")
    # Strip ```json ... ``` or ``` ... ``` fences
    if raw.startswith("```"):
        lines = raw.splitlines()
        inner = [l for l in lines[1:] if l.strip() != "```"]
        raw = "\n".join(inner).strip()
    # Find JSON object if model added surrounding text
    start = raw.find("{")
    end = raw.rfind("}") + 1
    if start != -1 and end > start:
        raw = raw[start:end]
    return json.loads(raw)


async def analyze_post(text: str, authority_score: float = 5.0, frequency_score: float = 1.0) -> AnalysisResult | None:
    """
    Deep analysis via Claude. Call only after classifier pre-filter passes.
    Returns None on API error to allow graceful degradation.
    """
    prompt = ANALYZER_V1.format(text=text[:4000])  # cap to avoid excessive tokens
    try:
        response = await _client.messages.create(
            model=settings.claude_model,
            max_tokens=512,
            system=[
                {
                    "type": "text",
                    "text": "You are a SaaS opportunity analyst. Always respond with valid JSON only.",
                    "cache_control": {"type": "ephemeral"},  # prompt caching
                }
            ],
            messages=[{"role": "user", "content": prompt}],
        )
        if not response.content:
            logger.warning("analyze_post: empty content list. stop_reason=%s", response.stop_reason)
            return None
        raw_text = response.content[0].text if hasattr(response.content[0], "text") else ""
        logger.debug("analyze_post raw: stop_reason=%s text=%r", response.stop_reason, raw_text[:200])
        data = _extract_json(raw_text)
    except (anthropic.APIError, json.JSONDecodeError, ValueError, IndexError) as e:
        logger.warning("analyze_post failed: %s", e)
        return None

    signals = OpportunitySignals(
        pain_score=float(data.get("pain_score", 0)),
        pay_intent_score=float(data.get("pay_intent_score", 0)),
        frequency_score=frequency_score,
        automation_score=float(data.get("automation_score", 0)),
        authority_score=authority_score,
    )
    score = calculate_opportunity_score(signals)
    return AnalysisResult(data, score)


async def generate_blueprint(opportunity_summary: str, source_text: str) -> dict[str, Any] | None:
    """Generate a full SaaS launch blueprint for a found opportunity."""
    prompt = BLUEPRINT_V1.format(
        opportunity_summary=opportunity_summary,
        source_text=source_text[:2000],
    )
    try:
        response = await _client.messages.create(
            model=settings.claude_model,
            max_tokens=2048,
            system=[
                {
                    "type": "text",
                    "text": "You are a startup advisor. Always respond with valid JSON only.",
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": prompt}],
        )
        if not response.content:
            return None
        raw_text = response.content[0].text if hasattr(response.content[0], "text") else ""
        return _extract_json(raw_text)
    except (anthropic.APIError, json.JSONDecodeError, ValueError, IndexError) as e:
        logger.warning("generate_blueprint failed: %s", e)
        return None
