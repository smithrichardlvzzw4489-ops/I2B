from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


SignalSource = Literal["hackernews", "reddit", "rss", "manual"]


class RawSignal(BaseModel):
    """Single ingested item before clustering."""

    id: str
    source: SignalSource
    title: str
    text: str = ""
    url: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    language_hint: str = "en"
    region_hint: str = "US"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ScoreBreakdown(BaseModel):
    pain: float = 0.0
    subscription_fit: float = 0.0
    competitor_gap: float = 0.0
    ship_7d: float = 0.0
    compliance_risk: float = 0.0  # higher is worse
    maintenance_cost: float = 0.0  # higher is worse
    trend_structural: float = 0.0
    trend_time_window: float = 0.0  # higher = better moment (not too early/late heuristically)
    falsifiability: float = 0.0
    optionality: float = 0.0


class TrendCard(BaseModel):
    """Structured hypothesis about a trend window."""

    id: str
    title: str
    summary: str
    trigger: Literal["tech", "platform", "regulation", "culture", "unknown"] = "unknown"
    leading_evidence: list[str] = Field(default_factory=list)
    lagging_evidence: list[str] = Field(default_factory=list)
    key_assumptions: list[str] = Field(default_factory=list)
    competitor_notes: str = ""
    recommended_probe: str = ""
    window_guess: Literal["early", "mid", "late", "unknown"] = "unknown"
    kill_signals: list[str] = Field(default_factory=list)
    signals: list[str] = Field(default_factory=list, description="RawSignal ids aggregated")
    created_at: datetime = Field(default_factory=utcnow)
    scores: ScoreBreakdown = Field(default_factory=ScoreBreakdown)
    total_score: float = 0.0


class Opportunity(BaseModel):
    """Actionable item derived from a TrendCard."""

    id: str
    trend_card_id: str
    name: str
    one_liner: str
    monetization: Literal["subscription", "one_time", "unlock", "hybrid"] = "hybrid"
    rationale: str
    aso_seed_keywords: list[str] = Field(default_factory=list)
    total_score: float = 0.0
    created_at: datetime = Field(default_factory=utcnow)


class PipelineRun(BaseModel):
    run_id: str
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    counts: dict[str, int] = Field(default_factory=dict)
