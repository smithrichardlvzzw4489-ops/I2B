from __future__ import annotations

from dataclasses import dataclass

from i2b.models import RawSignal
from i2b.processors.normalize import combined_text, token_set


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


@dataclass
class UnionFind:
    parent: list[int]

    @classmethod
    def create(cls, n: int) -> UnionFind:
        return cls(list(range(n)))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def cluster_signals(signals: list[RawSignal], similarity: float) -> list[list[RawSignal]]:
    if not signals:
        return []
    texts = [combined_text(s) for s in signals]
    sets = [token_set(t) for t in texts]
    uf = UnionFind.create(len(signals))
    for i in range(len(signals)):
        for j in range(i + 1, len(signals)):
            if jaccard(sets[i], sets[j]) >= similarity:
                uf.union(i, j)
    buckets: dict[int, list[RawSignal]] = {}
    for i, s in enumerate(signals):
        r = uf.find(i)
        buckets.setdefault(r, []).append(s)
    # drop singleton micro-clusters optionally? keep all for trend mining
    return list(buckets.values())
