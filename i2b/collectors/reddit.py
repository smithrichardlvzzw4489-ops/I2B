from __future__ import annotations

import base64
import time
from typing import Any

import httpx

from i2b.config import Settings
from i2b.models import RawSignal


OAUTH_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
OAUTH_API = "https://oauth.reddit.com"


def _reddit_token(client: httpx.Client, settings: Settings) -> str | None:
    if not settings.reddit_client_id or not settings.reddit_client_secret:
        return None
    basic = base64.b64encode(f"{settings.reddit_client_id}:{settings.reddit_client_secret}".encode()).decode()
    headers = {
        "Authorization": f"Basic {basic}",
        "User-Agent": settings.reddit_user_agent,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    r = client.post(OAUTH_TOKEN_URL, headers=headers, data={"grant_type": "client_credentials"}, timeout=30.0)
    if r.status_code != 200:
        return None
    return str(r.json().get("access_token") or "")


def _map_post_children(data: dict[str, Any], sub: str) -> list[RawSignal]:
    out: list[RawSignal] = []
    for child in (data.get("data") or {}).get("children") or []:
        c = child.get("data") or {}
        pid = c.get("id")
        if not pid:
            continue
        title = (c.get("title") or c.get("selftext") or "").strip()
        if not title:
            continue
        url = (c.get("url") or "").strip()
        text = (c.get("selftext") or "").strip()
        out.append(
            RawSignal(
                id=f"reddit:{sub}:{pid}",
                source="reddit",
                title=title[:500],
                text=text[:4000],
                url=f"https://www.reddit.com{c.get('permalink')}" if c.get("permalink") else url,
                metadata={
                    "subreddit": sub,
                    "score": c.get("score"),
                    "num_comments": c.get("num_comments"),
                    "created_utc": c.get("created_utc"),
                },
            )
        )
    return out


def _get_json(client: httpx.Client, url: str, params: dict[str, Any], headers: dict[str, str]) -> dict[str, Any] | None:
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            r = client.get(url, params=params, headers=headers)
            if r.status_code != 200:
                return None
            return r.json()
        except (httpx.RemoteProtocolError, httpx.ReadTimeout, httpx.TransportError) as e:
            last_err = e
            time.sleep(0.6 * (2**attempt))
    if last_err:
        raise last_err
    return None


def collect_reddit(settings: Settings) -> list[RawSignal]:
    subs = [s.strip() for s in settings.default_subreddits.split(",") if s.strip()]
    signals: list[RawSignal] = []
    base_headers = {"User-Agent": settings.reddit_user_agent}

    transport = httpx.HTTPTransport(retries=3)
    with httpx.Client(timeout=httpx.Timeout(60.0, read=60.0), transport=transport) as client:
        token = _reddit_token(client, settings)
        auth_headers = {**base_headers}
        if token:
            auth_headers["Authorization"] = f"Bearer {token}"

        for sub in subs:
            # Unauthenticated old.reddit JSON is flaky; keep payloads small unless OAuth is enabled.
            hard_limit = min(settings.reddit_max_posts_per_sub, 100)
            limit = hard_limit if token else min(hard_limit, 25)
            if token:
                url = f"{OAUTH_API}/r/{sub}/new"
                data = _get_json(client, url, {"limit": limit, "raw_json": 1}, auth_headers)
            else:
                params = {"limit": limit, "raw_json": 1}
                data = _get_json(client, f"https://old.reddit.com/r/{sub}/new.json", params, base_headers)
                if not data:
                    data = _get_json(client, f"https://www.reddit.com/r/{sub}/new.json", params, base_headers)
            if not data:
                continue
            children = _map_post_children(data, sub)
            signals.extend(children)
    return signals
