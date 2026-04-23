from __future__ import annotations

from urllib.parse import urlparse


def link_label(url: str, index: int) -> str:
    """Public-facing link text (no internal IDs)."""
    try:
        host = urlparse(url).netloc
    except Exception:
        host = ""
    if host:
        return f"外部参考来源 {index}（{host}）"
    return f"外部参考来源 {index}"


def mask_run_label(started_at: str) -> str:
    """Avoid exposing UUID run_id in UI."""
    if not started_at:
        return "—"
    # Prefer human-readable time as the row label
    return started_at.replace("T", " ").replace("+00:00", " UTC")
