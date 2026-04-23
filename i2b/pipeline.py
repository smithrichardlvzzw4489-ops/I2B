from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Literal

from i2b.collectors.hackernews import collect_hackernews
from i2b.collectors.reddit import collect_reddit
from i2b.collectors.rss import collect_rss
from i2b.config import Settings, default_settings
from i2b.llm.enrich import enrich_trend_card
from i2b.models import Opportunity, RawSignal, TrendCard, utcnow
from i2b.processors.cluster import cluster_signals
from i2b.processors.normalize import combined_text
from i2b.scoring.engine import score_text, suggest_monetization
from i2b.storage import Storage, new_run_id


def _safe_collect(fn: Callable[[], list[RawSignal]]) -> list[RawSignal]:
    try:
        return fn()
    except Exception:
        # Automated runs must not fail the whole pipeline on one flaky source.
        return []


def _pick_title(cluster: list[RawSignal]) -> str:
    def score(s: RawSignal) -> int:
        md = s.metadata or {}
        if s.source == "hackernews":
            return int(md.get("points") or 0)
        if s.source == "reddit":
            return int(md.get("score") or 0)
        return 0

    cluster_sorted = sorted(cluster, key=score, reverse=True)
    for s in cluster_sorted:
        if s.title.strip():
            return s.title.strip()[:180]
    return "未命名主题聚合"


def _trigger_from_text(t: str) -> Literal["tech", "platform", "regulation", "culture", "unknown"]:
    tl = t.lower()
    if any(k in tl for k in ("regulation", "policy", "law", "fda", "eu ", "dma", "antitrust")):
        return "regulation"
    if any(k in tl for k in ("app store", "apple", "ios", "iphone", "ipad", "vision pro", "swift")):
        return "platform"
    if any(k in tl for k in ("culture", "consumer", "habit", "behavior", "tiktok", "social norm")):
        return "culture"
    if any(k in tl for k in ("model", "llm", "ai", "gpu", "on-device", "research", "paper", "arxiv")):
        return "tech"
    return "unknown"


def build_trend_card(cluster: list[RawSignal]) -> TrendCard:
    blob = "\n".join(combined_text(s) for s in cluster)
    ids_sorted = sorted(s.id for s in cluster)
    cid = hashlib.sha256("\n".join(ids_sorted).encode("utf-8")).hexdigest()[:22]

    leading: list[str] = []
    lagging: list[str] = []
    for s in cluster:
        u = (s.url or "").strip()
        if not u:
            continue
        if s.source in ("rss", "hackernews"):
            leading.append(u)
        if s.source == "reddit":
            lagging.append(u)

    title = _pick_title(cluster)
    lines = []
    for s in cluster[:6]:
        if s.title.strip():
            lines.append(f"- {s.title.strip()}")
    summary = "同类公开信息摘要：\n" + "\n".join(lines) if lines else "暂无可读摘要。"

    assumptions = [
        "目标用户会在 2–4 周内重复完成同一类任务，从而可以用留存曲线做初步验证。",
        "用一个很窄的 iOS 功能切片，就有机会在不做大型后台的前提下展示差异化价值。",
    ]

    probe = (
        "建议优先面向美国区用户，用 SwiftUI 做一个“只做一件事”的小版本；"
        "同时接入订阅与一次性解锁以便对比付费意愿，并配置远程开关与基础埋点（激活、试用、付费）。"
    )

    return TrendCard(
        id=f"tc:{cid}",
        title=title,
        summary=summary[:1200],
        trigger=_trigger_from_text(blob),
        leading_evidence=list(dict.fromkeys(leading))[:12],
        lagging_evidence=list(dict.fromkeys(lagging))[:12],
        key_assumptions=assumptions,
        competitor_notes="可在后续人工补充：结合美国区应用商店关键词与竞品页，核对是否仍存在明显空白。",
        recommended_probe=probe,
        window_guess="unknown",
        kill_signals=[
            "小规模试用用户在 14 天内没有形成可重复的回访或使用路径。",
            "头部产品把同类差异点以免费功能形式快速覆盖。",
            "合规与资质要求明显超出个人或小团队可承担范围（如医疗诊断、投资建议等）。",
        ],
        signals=[s.id for s in cluster],
    )


def build_opportunity(card: TrendCard, *, gated: bool = True) -> Opportunity:
    monetization = suggest_monetization(card.scores.subscription_fit, card.scores.compliance_risk)
    m: Literal["subscription", "one_time", "unlock", "hybrid"]
    if monetization == "subscription":
        m = "subscription"
    elif monetization == "one_time":
        m = "one_time"
    elif monetization == "unlock":
        m = "unlock"
    else:
        m = "hybrid"

    oid = hashlib.sha256(f"{card.id}:{m}".encode("utf-8")).hexdigest()[:22]
    title_tokens = [w for w in "".join(ch if ch.isalnum() else " " for ch in card.title.lower()).split() if len(w) >= 4]
    aso = sorted(set(title_tokens), key=len, reverse=True)[:12]

    gate_cn = "达到分数门槛" if gated else "按排名择优展示"
    return Opportunity(
        id=f"op:{oid}",
        trend_card_id=card.id,
        name=card.title[:80],
        one_liner=card.summary.split("\n", 1)[0][:240],
        monetization=m,
        rationale=(
            f"系统依据公开信息与规则模型给出排序（{gate_cn}）。综合参考分约 {card.total_score:.1f}，用于阅读与讨论参考。"
        ),
        aso_seed_keywords=aso,
        total_score=card.total_score,
    )


def run_once(settings: Settings | None = None) -> str:
    settings = settings or default_settings()
    run_id = new_run_id()
    started = utcnow()
    storage = Storage(settings.data_dir, run_id)

    signals: list[RawSignal] = []
    hn = _safe_collect(lambda: collect_hackernews(settings))
    rd = _safe_collect(lambda: collect_reddit(settings))
    rs = _safe_collect(lambda: collect_rss(settings))
    signals.extend(hn)
    signals.extend(rd)
    signals.extend(rs)

    by_id: dict[str, RawSignal] = {s.id: s for s in signals}
    signals = list(by_id.values())

    storage.upsert_signals(signals)
    for s in signals:
        storage.append_run_jsonl("raw_signals", s.model_dump(mode="json"))

    clusters = cluster_signals(signals, settings.cluster_similarity)

    cards: list[TrendCard] = []
    opps: list[Opportunity] = []
    for cluster in clusters:
        blob = "\n".join(combined_text(s) for s in cluster)
        card = build_trend_card(cluster)
        scores, total = score_text(blob)
        card.scores = scores
        card.total_score = total
        card = enrich_trend_card(settings, card, blob)
        cards.append(card)

    eligible = [c for c in cards if c.total_score >= settings.opportunity_min_score]
    gated = True
    if not eligible:
        eligible = sorted(cards, key=lambda c: c.total_score, reverse=True)[: settings.opportunity_top_k]
        gated = False
    opps = [build_opportunity(c, gated=gated) for c in eligible]

    storage.save_trend_cards(cards)
    storage.save_opportunities(opps)

    finished = datetime.now(timezone.utc)
    counts = {
        "signals": len(signals),
        "signals_hackernews": len(hn),
        "signals_reddit": len(rd),
        "signals_rss": len(rs),
        "clusters": len(clusters),
        "trend_cards": len(cards),
        "opportunities": len(opps),
    }
    storage.record_run(run_id, started, finished, counts)
    storage.append_run_jsonl(
        "run_summary",
        {"run_id": run_id, "counts": counts, "finished_at": finished.isoformat()},
    )
    return run_id


__all__ = ["run_once", "build_trend_card", "build_opportunity"]
