from __future__ import annotations

import hashlib
import html
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
import httpx

from i2b.config import Settings
from i2b.models import RawSignal


def _parse_published(entry: dict[str, Any]) -> str | None:
    for k in ("published", "updated"):
        v = entry.get(k)
        if not v:
            continue
        try:
            dt = parsedate_to_datetime(v)
            return dt.isoformat()
        except (TypeError, ValueError):
            continue
    if entry.get("published_parsed"):
        try:
            t = entry["published_parsed"]
            return datetime(*t[:6], tzinfo=timezone.utc).isoformat()
        except Exception:
            return None
    return None


def collect_rss(settings: Settings) -> list[RawSignal]:
    feeds = [u.strip() for u in settings.default_rss_feeds.split(";") if u.strip()]
    signals: list[RawSignal] = []
    with httpx.Client(timeout=45.0, headers={"User-Agent": settings.reddit_user_agent}) as http:
        for feed_url in feeds:
            try:
                r = http.get(feed_url)
                r.raise_for_status()
                parsed = feedparser.parse(r.content)
            except Exception:
                continue
            for i, entry in enumerate(parsed.entries or []):
                title = html.unescape((entry.get("title") or "").strip())
                if not title:
                    continue
                link = (entry.get("link") or "").strip()
                summary = html.unescape((entry.get("summary") or entry.get("description") or "").strip())
                stable = f"{feed_url}|{link}|{title}".encode("utf-8", errors="ignore")
                eid = hashlib.sha256(stable).hexdigest()[:24]
                signals.append(
                    RawSignal(
                        id=f"rss:{eid}",
                        source="rss",
                        title=title[:500],
                        text=summary[:8000],
                        url=link,
                        metadata={
                            "feed": feed_url,
                            "published": _parse_published(entry),
                            "idx": i,
                        },
                    )
                )
    return signals
