"""Small retrieval layer (RAG) over past incidents and runbooks.

Uses a dependency-free BM25 ranking so it runs anywhere (CI, air-gapped
labs). In production this would sit on a vector store or the ITSM search API.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parents[1] / "data"
TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.docs = [tokens(d) for d in docs]
        self.k1, self.b = k1, b
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokens(query)
        out = []
        for d in self.docs:
            tf = Counter(d)
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            out.append(s)
        return out


class Knowledge:
    def __init__(self, incidents: list[dict], runbooks: dict[str, dict]):
        self.incidents = incidents
        self.runbooks = runbooks
        self._index = BM25([" ".join(str(v) for v in i.values()) for i in incidents]) if incidents else None

    @classmethod
    def load(cls, data_dir: Path = DATA) -> Knowledge:
        inc = yaml.safe_load((data_dir / "past_incidents.yaml").read_text(encoding="utf-8")) or {}
        rb = yaml.safe_load((data_dir / "runbooks.yaml").read_text(encoding="utf-8")) or {}
        return cls(inc.get("incidents", []), rb.get("runbooks", {}))

    def search_incidents(self, query: str, k: int = 3) -> list[dict]:
        if not self._index:
            return []
        ranked = sorted(zip(self._index.scores(query), self.incidents), key=lambda x: -x[0])
        return [dict(i, score=round(s, 2)) for s, i in ranked[:k] if s > 0]

    def runbook(self, fault_type: str) -> dict | None:
        return self.runbooks.get(fault_type)
