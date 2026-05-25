"""Versioned prompt templates. Version prefix = v1_ for first release."""

ANALYZER_V1 = """\
You are an AI analyst specialized in finding SaaS and micro-SaaS business opportunities.

Analyze the following text and extract signals. Return ONLY valid JSON, no extra text.

Text to analyze:
<text>
{text}
</text>

Return this exact JSON structure:
{{
  "has_opportunity": true/false,
  "pain_score": 0-10,
  "pay_intent_score": 0-10,
  "automation_score": 0-10,
  "niche": "one of: B2B_SaaS / B2C_Tool / API_Service / Content / Marketplace / Other",
  "tags": ["tag1", "tag2"],
  "summary": "1-2 sentence opportunity summary in Russian",
  "pain_description": "what exact problem/pain was described",
  "pay_signals": "exact phrases indicating willingness to pay (empty string if none)"
}}

Scoring guide:
- pain_score: 0=no pain, 5=mild frustration, 10=critical recurring problem with explicit complaint
- pay_intent_score: 0=no signal, 5=implicit (looking for tool), 10=explicit ("I'll pay", "who charges for this")
- automation_score: 0=not automatable, 5=partially, 10=fully automatable with software

Only set has_opportunity=true if pain_score >= 4 OR pay_intent_score >= 3.
"""

BLUEPRINT_V1 = """\
You are a startup advisor helping indie hackers and solo founders launch their first SaaS product.

Based on this opportunity, generate a complete SaaS launch blueprint. Return ONLY valid JSON.

Opportunity:
<opportunity>
{opportunity_summary}
</opportunity>

Original source text:
<source>
{source_text}
</source>

Return this exact JSON structure:
{{
  "product_name": "catchy name for the product",
  "tagline": "one-line value proposition",
  "icp": "ideal customer profile in 2 sentences",
  "problem": "core problem being solved",
  "mvp_features": [
    "feature 1 (must-have)",
    "feature 2 (must-have)",
    "feature 3 (nice-to-have)"
  ],
  "tech_stack": {{
    "backend": "fastest option to ship",
    "frontend": "fastest option to ship",
    "payments": "Stripe or equivalent",
    "hosting": "cheapest/easiest"
  }},
  "pricing": {{
    "model": "subscription/one-time/usage",
    "free_tier": "what's free",
    "paid_plan": "$X/month for what"
  }},
  "days_to_mvp": 5-30,
  "gtm": [
    "first 10 customers channel 1",
    "first 10 customers channel 2"
  ],
  "risks": ["risk 1", "risk 2"],
  "validation_step": "fastest way to validate before building (1 sentence)"
}}

Be specific and actionable. Prefer Python/FastAPI or no-code tools for speed. Prices in USD.
"""

SCORER_SUMMARY_V1 = """\
Given these opportunity signals, write a 2-sentence summary in Russian that explains:
1. What problem this solves
2. Why it could make money

Pain score: {pain_score}/10
Pay intent score: {pay_intent_score}/10
Opportunity score: {opportunity_score}/100
Tags: {tags}
Original pain: {pain_description}

Return only the summary text, no JSON.
"""
