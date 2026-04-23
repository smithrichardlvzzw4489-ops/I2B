from __future__ import annotations

import json
from typing import Any

from i2b.config import Settings
from i2b.models import TrendCard


def enrich_trend_card(settings: Settings, card: TrendCard, evidence_blob: str) -> TrendCard:
    if not settings.openai_api_key:
        return card
    try:
        from openai import OpenAI
    except Exception:
        return card

    client = OpenAI(api_key=settings.openai_api_key)
    keys = [
        "title",
        "summary",
        "trigger",
        "key_assumptions",
        "recommended_probe",
        "window_guess",
        "kill_signals",
        "competitor_notes",
    ]
    prompt = (
        "你是面向中国读者的趋势分析助手。请阅读下面的英文/中文混合证据簇，"
        "输出**仅包含**以下键的 JSON："
        + json.dumps(keys, ensure_ascii=False)
        + "。\n"
        "严格要求：\n"
        "- title、summary、key_assumptions、recommended_probe、kill_signals、competitor_notes 必须使用**简体中文**。\n"
        "- trigger 只能取：tech|platform|regulation|culture|unknown（小写英文枚举）。\n"
        "- window_guess 只能取：early|mid|late|unknown（小写英文枚举）。\n"
        "- 内容要具体、可验证，避免空洞 hype。\n\n"
        "证据簇：\n"
        + evidence_blob[:12000]
    )
    try:
        resp = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "只输出紧凑 JSON，不要 Markdown。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        content = (resp.choices[0].message.content or "").strip()
        if content.startswith("```"):
            lines = content.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            content = "\n".join(lines).strip()
        data: dict[str, Any] = json.loads(content)
    except Exception:
        return card

    trigger = data.get("trigger", card.trigger)
    if trigger not in ("tech", "platform", "regulation", "culture", "unknown"):
        trigger = "unknown"
    wg = data.get("window_guess", card.window_guess)
    if wg not in ("early", "mid", "late", "unknown"):
        wg = "unknown"

    return card.model_copy(
        update={
            "title": str(data.get("title") or card.title)[:180],
            "summary": str(data.get("summary") or card.summary)[:1200],
            "trigger": trigger,
            "key_assumptions": list(data.get("key_assumptions") or card.key_assumptions)[:8],
            "recommended_probe": str(data.get("recommended_probe") or card.recommended_probe)[:800],
            "window_guess": wg,
            "kill_signals": list(data.get("kill_signals") or card.kill_signals)[:8],
            "competitor_notes": str(data.get("competitor_notes") or card.competitor_notes)[:1200],
        }
    )
