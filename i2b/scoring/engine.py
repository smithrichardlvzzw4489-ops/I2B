from __future__ import annotations

import re

from i2b.models import ScoreBreakdown


def _count_any(text: str, patterns: list[re.Pattern[str]]) -> int:
    return sum(1 for p in patterns if p.search(text))


def score_text(blob: str) -> tuple[ScoreBreakdown, float]:
    """
    Heuristic 0..100 per axis (higher better), except risks where higher=worse.
    """
    t = blob.lower()

    pain_pats = [
        re.compile(r"\b(hate|annoying|frustrat|broken|slow|bug|unusable|terrible|worst)\b"),
        re.compile(r"\b(request|feature|wish|need|missing|lack|doesn\x27t work)\b"),
        re.compile(r"\b(pain|problem|issue)\b"),
    ]
    sub_pats = [
        re.compile(r"\b(subscription|monthly|annual|saas|pro plan|teams|sync across)\b"),
        re.compile(r"\b(workflow|automation|pipeline|dashboard|analytics)\b"),
        re.compile(r"\b(cloud|backup|collab|workspace)\b"),
    ]
    gap_pats = [
        re.compile(r"\b(no good|nothing like|alternatives|why isn\x27t there)\b"),
        re.compile(r"\b(gap|underserved|greenfield)\b"),
        re.compile(r"\b(if only|someone should build)\b"),
    ]
    ship_pats = [
        re.compile(r"\b(swiftui|ios|iphone|ipad|widget|shortcut|share extension)\b"),
        re.compile(r"\b(mvp|weekend project|small app|simple tool)\b"),
        re.compile(r"\b(api|sdk|storekit)\b"),
    ]
    risk_pats = [
        re.compile(r"\b(diagnos|prescription|medical advice|fda)\b"),
        re.compile(r"\b(legal advice|attorney|lawyer)\b"),
        re.compile(r"\b(investment advice|financial advice|trading signals)\b"),
        re.compile(r"\b(casino|gambling|crypto pump|ico)\b"),
        re.compile(r"\b(child|kid|student)\b.*\b(track|monitor|spy)\b"),
    ]
    maint_pats = [
        re.compile(r"\b(moderation|marketplace|ugc|social network)\b"),
        re.compile(r"\b(24/7|customer support|sla)\b"),
        re.compile(r"\b(scraper|crawl|scraping)\b"),
    ]
    struct_pats = [
        re.compile(r"\b(regulation|policy|dma|antitrust|app store)\b"),
        re.compile(r"\b(on-device|edge|local model|apple silicon|neural engine)\b"),
        re.compile(r"\b(spatial|vision pro|realitykit|arkit)\b"),
        re.compile(r"\b(llm|gpt|openai|anthropic|gemini|rag|embedding)\b"),
        re.compile(r"\b(new platform|ecosystem shift|paradigm)\b"),
    ]
    timing_pats_early = [re.compile(r"\b(early|experimental|research|lab)\b")]
    timing_pats_mid = [re.compile(r"\b(growing|adoption|shipping|production)\b")]
    timing_pats_late = [re.compile(r"\b(crowded|commoditized|saturated)\b")]
    falsif_pats = [
        re.compile(r"\b(if we see|hypothesis|measure|metric|a/b|experiment)\b"),
        re.compile(r"\b(validate|signal|conversion|retention)\b"),
    ]
    opt_pats = [
        re.compile(r"\b(platform|suite|api|plugin|extension|sdk)\b"),
        re.compile(r"\b(series|family|bundle)\b"),
    ]

    pain = min(100.0, 18.0 * _count_any(t, pain_pats) + min(40.0, len(t) / 80.0))
    subscription_fit = min(100.0, 22.0 * _count_any(t, sub_pats))
    competitor_gap = min(100.0, 28.0 * _count_any(t, gap_pats))
    ship_7d = min(100.0, 22.0 * _count_any(t, ship_pats) + (10.0 if "swift" in t or "ios" in t else 0.0))
    compliance_risk = min(100.0, 35.0 * _count_any(t, risk_pats))
    maintenance_cost = min(100.0, 25.0 * _count_any(t, maint_pats))
    trend_structural = min(100.0, 18.0 * _count_any(t, struct_pats))
    trend_time_window = 50.0
    if _count_any(t, timing_pats_late):
        trend_time_window = 35.0
    if _count_any(t, timing_pats_mid):
        trend_time_window = 70.0
    if _count_any(t, timing_pats_early):
        trend_time_window = 60.0
    falsifiability = min(100.0, 25.0 * _count_any(t, falsif_pats) + 25.0)
    optionality = min(100.0, 22.0 * _count_any(t, opt_pats))

    bd = ScoreBreakdown(
        pain=pain,
        subscription_fit=subscription_fit,
        competitor_gap=competitor_gap,
        ship_7d=ship_7d,
        compliance_risk=compliance_risk,
        maintenance_cost=maintenance_cost,
        trend_structural=trend_structural,
        trend_time_window=trend_time_window,
        falsifiability=falsifiability,
        optionality=optionality,
    )

    total = (
        0.18 * pain
        + 0.14 * subscription_fit
        + 0.10 * competitor_gap
        + 0.14 * ship_7d
        + 0.16 * trend_structural
        + 0.08 * trend_time_window
        + 0.06 * falsifiability
        + 0.06 * optionality
        - 0.22 * compliance_risk
        - 0.12 * maintenance_cost
    )
    total = max(0.0, min(100.0, total))
    return bd, total


def suggest_monetization(subscription_fit: float, compliance_risk: float) -> str:
    if compliance_risk >= 45:
        return "one_time"
    if subscription_fit >= 62:
        return "subscription"
    if subscription_fit >= 40:
        return "hybrid"
    return "unlock"
