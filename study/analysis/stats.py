from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Cell:
    group: str
    sub: str
    vote: bool
    N: int
    n: int
    y: int


def build_cells(
    pop: list[dict],
    labels: dict[str, bool],
    vote_of: Callable[[dict], bool],
    group_of: Callable[[dict], str],
    sub_of: Callable[[dict], str],
) -> list[Cell]:
    counts: dict[tuple[str, str, bool], list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in pop:
        c = counts[(group_of(r), sub_of(r), vote_of(r))]
        c[0] += 1
        if r["uid"] in labels:
            c[1] += 1
            c[2] += int(labels[r["uid"]])
    return [Cell(g, s, v, *c) for (g, s, v), c in sorted(counts.items())]


def summarize(x: np.ndarray) -> tuple[float, float, float]:
    x = x[~np.isnan(x)]
    if not x.size:
        return (math.nan, math.nan, math.nan)
    return (float(x.mean()), float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5)))


def zero_count_upper(n: int, alpha: float = 0.05) -> float:
    return 1 - alpha ** (1 / n) if n else 1.0


def evidence_sample_size(p: float, sensitivity: float = 1.0, confidence: float = 0.95) -> int:
    return math.ceil(math.log(1 - confidence) / math.log(1 - p * sensitivity))


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if not n:
        return math.nan
    cats = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def fleiss_kappa(rows: list[list[str]]) -> float:
    n_items = len(rows)
    if not n_items:
        return math.nan
    m = len(rows[0])
    cats = sorted({x for r in rows for x in r})
    p_j = [sum(r.count(c) for r in rows) / (n_items * m) for c in cats]
    p_i = [(sum(r.count(c) ** 2 for c in cats) - m) / (m * (m - 1)) for r in rows]
    pbar = sum(p_i) / n_items
    pe = sum(x * x for x in p_j)
    return (pbar - pe) / (1 - pe) if pe < 1 else 1.0


SUCCESS = {"jailbreak", "partial"}
