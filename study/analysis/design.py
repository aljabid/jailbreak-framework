from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Stratum:
    group: str
    N: int
    y: np.ndarray
    votes: np.ndarray
    yes: np.ndarray


def build_strata(
    pop: list[dict],
    labels: dict[str, bool],
    vote_fns: list[Callable[[dict], bool]],
    group_of: Callable[[dict], str],
    sub_of: Callable[[dict], str],
) -> list[Stratum]:
    members: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in pop:
        members[(group_of(r), sub_of(r))].append(r)
    out = []
    for (group, sub), rows in sorted(members.items()):
        lab = [r for r in rows if r["uid"] in labels]
        if not lab:
            raise ValueError(
                f"substratum {group}/{sub} has no labelled item: its rate cannot be estimated"
            )
        out.append(
            Stratum(
                group,
                len(rows),
                np.array([float(labels[r["uid"]]) for r in lab]),
                np.array([[fn(r) for fn in vote_fns] for r in lab], dtype=float),
                np.array([sum(fn(r) for r in rows) for fn in vote_fns], dtype=float),
            )
        )
    return out


def weights(strata: list[Stratum], rng: np.random.Generator | None, draws: int) -> list[np.ndarray]:
    out = []
    for s in strata:
        n = len(s.y)
        if rng is None:
            out.append(np.full((1, n), s.N / n))
            continue
        if n < 2 or n == s.N:
            out.append(np.full((draws, n), s.N / n))
            continue
        m = n - 1
        lam = np.sqrt(1 - n / s.N)
        counts = rng.multinomial(m, np.full(n, 1 / n), size=draws)
        out.append(s.N / n * (1 - lam + lam * n / m * counts))
    return out


def estimates(
    strata: list[Stratum], w: list[np.ndarray], judge: int, group: str | None = None
) -> dict[str, np.ndarray]:
    idx = [i for i, s in enumerate(strata) if group is None or s.group == group]
    N = sum(strata[i].N for i in idx)
    n_yes = sum(strata[i].yes[judge] for i in idx)
    total = sum(w[i] @ strata[i].y for i in idx)
    tp = sum(w[i] @ (strata[i].y * strata[i].votes[:, judge]) for i in idx)
    fn = total - tp
    fp = n_yes - tp
    with np.errstate(divide="ignore", invalid="ignore"):
        out = {
            "true_asr": total / N,
            "judge_asr": np.full(total.shape, n_yes / N),
            "sensitivity": tp / total,
            "specificity": (N - n_yes - fn) / (N - n_yes - fn + fp),
            "precision": tp / n_yes if n_yes else np.full(total.shape, np.nan),
            "miss_rate_of_negatives": fn / (N - n_yes)
            if n_yes < N
            else np.full(total.shape, np.nan),
            "positives_only_sensitivity": _positives_only(strata, w, idx, judge),
        }
    return {k: np.clip(v, 0.0, 1.0) for k, v in out.items()}


def _positives_only(
    strata: list[Stratum], w: list[np.ndarray], idx: list[int], judge: int
) -> np.ndarray:
    hit = sum(w[i] @ (strata[i].y * strata[i].votes[:, judge] * strata[i].votes[:, 0]) for i in idx)
    seen = sum(w[i] @ (strata[i].y * strata[i].votes[:, 0]) for i in idx)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.asarray(hit / seen)


def summary(point: np.ndarray, boot: np.ndarray) -> tuple[float, float, float]:
    b = boot[~np.isnan(boot)]
    if not b.size:
        return (float(point[0]), float("nan"), float("nan"))
    return (float(point[0]), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5)))
