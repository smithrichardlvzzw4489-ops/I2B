from __future__ import annotations

import re

from i2b.models import RawSignal

_WORD = re.compile(r"[a-z0-9]{2,}", re.IGNORECASE)


def normalize_text(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def token_set(s: str) -> set[str]:
    return {m.group(0).lower() for m in _WORD.finditer(s)}


def combined_text(sig: RawSignal) -> str:
    return normalize_text(f"{sig.title}\n{sig.text}")
