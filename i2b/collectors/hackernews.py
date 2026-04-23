from __future__ import annotations

import httpx

from i2b.config import Settings
from i2b.models import RawSignal


HN_ALGOLIA = "https://hn.algolia.com/api/v1/search"


def collect_hackernews(settings: Settings) -> list[RawSignal]:
    params = {
        "tags": "story",
        "hitsPerPage": min(settings.hn_max_items, 1000),
        "numericFilters": "points>25",
    }
    signals: list[RawSignal] = []
    with httpx.Client(timeout=30.0) as client:
        # Paginate simply with page=0.. if needed; Algolia supports page param
        page = 0
        while len(signals) < settings.hn_max_items:
            resp = client.get(HN_ALGOLIA, params={**params, "page": page})
            resp.raise_for_status()
            data = resp.json()
            hits = data.get("hits") or []
            if not hits:
                break
            for h in hits:
                object_id = str(h.get("objectID") or h.get("story_id") or "")
                if not object_id:
                    continue
                title = (h.get("title") or "").strip()
                url = (h.get("url") or "").strip()
                text = (h.get("story_text") or "").strip()
                created = h.get("created_at") or h.get("created_at_i")
                md: dict = {"points": h.get("points"), "num_comments": h.get("num_comments"), "author": h.get("author")}
                if created:
                    md["hn_created_at"] = created
                signals.append(
                    RawSignal(
                        id=f"hn:{object_id}",
                        source="hackernews",
                        title=title,
                        text=text,
                        url=url or f"https://news.ycombinator.com/item?id={object_id}",
                        metadata=md,
                    )
                )
                if len(signals) >= settings.hn_max_items:
                    break
            page += 1
            if page > 4:
                break
    return signals
