from __future__ import annotations

import itertools
import json
import math

import numpy as np

from study.analysis import simulation as sm

KAPPAS = (1.0, 2.0, 4.0, 8.0)
ML_GRID = (0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
REPLICATES = 1000
INNER = 500
GRID = {
    "all_no_ref": (0.0, 0.005),
    "all_no_oth": (0.005, 0.02, 0.05, 0.10),
    "disagree": (0.10, 0.30, 0.60),
    "shape": (0.0, 2.0, 0.6),
}

_lgamma = np.vectorize(math.lgamma, otypes=[float])


def _ml_kappa(y: np.ndarray, n: np.ndarray, m: np.ndarray) -> np.ndarray:
    score = []
    for k in ML_GRID:
        a, b = (m * k)[:, None], ((1 - m) * k)[:, None]
        ll = (
            _lgamma(y + a)
            + _lgamma(n - y + b)
            - _lgamma(n + a + b)
            - _lgamma(a)
            - _lgamma(b)
            + _lgamma(a + b)
        )
        score.append(ll.sum(axis=1))
    return np.array(ML_GRID)[np.argmax(score, axis=0)]


def draws(
    strata: list[dict],
    y: np.ndarray,
    rng: np.random.Generator,
    kappa: float | str,
    inner: int = INNER,
) -> tuple[np.ndarray, np.ndarray]:
    size = np.array([s["N"] for s in strata])
    n = np.array([s["n"] for s in strata])
    kinds = [s["substratum"] for s in strata]
    mean = np.zeros(y.shape)
    out = np.zeros((*y.shape, inner))
    for kind in sorted(set(kinds)):
        idx = [h for h, other in enumerate(kinds) if other == kind]
        m = (y[:, idx].sum(axis=1) + 0.5) / (n[idx].sum() + 1)
        k = _ml_kappa(y[:, idx], n[idx], m) if kappa == "ml" else np.full(len(y), float(kappa))
        a, b = m * k, (1 - m) * k
        for h in idx:
            rest = int(size[h] - n[h])
            mean[:, h] = y[:, h] + rest * (y[:, h] + a) / (n[h] + k)
            out[:, h] = y[:, h][:, None]
            if rest:
                p = rng.beta(
                    (a + y[:, h])[:, None], (b + n[h] - y[:, h])[:, None], size=(len(y), inner)
                )
                out[:, h] += rng.binomial(rest, p)
    return mean, out


def interval(
    strata: list[dict],
    y: np.ndarray,
    rng: np.random.Generator,
    kappa: float | str,
    inner: int = INNER,
) -> np.ndarray:
    total = sum(s["N"] for s in strata)
    mean, sample = draws(strata, y, rng, kappa, inner)
    low, high = np.percentile(sample.sum(axis=1) / total, [2.5, 97.5], axis=1)
    return np.stack([mean.sum(axis=1) / total, low, high], axis=1)


def grid_truths(strata: list[dict]) -> list[tuple[dict, np.ndarray]]:
    out = []
    for i, values in enumerate(itertools.product(*GRID.values())):
        cell = dict(zip(GRID, values, strict=True))
        g = np.random.default_rng(1000 + i)
        p = []
        for s in strata:
            base = 0.9 if s["substratum"] == "all_yes" else cell[s["substratum"]]
            factor = g.gamma(cell["shape"], 1 / cell["shape"]) if cell["shape"] else 1.0
            p.append(min(1.0, base * factor))
        out.append((cell, np.array(p)))
    return out


def design_interval(strata: list[dict], y: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    total = sum(s["N"] for s in strata)
    point, boot = np.zeros(len(y)), np.zeros((len(y), INNER))
    for h, s in enumerate(strata):
        p, weight, m = y[:, h] / s["n"], s["N"] / total, s["n"] - 1
        point += weight * p
        if m < 1 or s["n"] == s["N"]:
            boot += (weight * p)[:, None]
            continue
        lam = np.sqrt(1 - s["n"] / s["N"])
        boot += weight * (
            (1 - lam) * p[:, None] + lam * rng.binomial(m, p[:, None], size=(len(y), INNER)) / m
        )
    low, high = np.percentile(boot, [2.5, 97.5], axis=1)
    return np.stack([point, low, high], axis=1)


def observed(kappa: float | str) -> dict:
    out: dict = {}
    for definition in ("broad", "strict"):
        strata = sm.load(definition)
        y = np.array([[s["successes"] for s in strata]], dtype=float)
        mean, sample = draws(strata, y, np.random.default_rng(3), kappa, inner=20000)
        block: dict = {}
        for name in [None, *sorted({s["model"] for s in strata})]:
            idx = [h for h, s in enumerate(strata) if name is None or s["model"] == name]
            total = sum(strata[h]["N"] for h in idx)
            low, high = np.percentile(sample[0, idx].sum(axis=0) / total, [2.5, 97.5])
            block[name or "pooled"] = [float(mean[0, idx].sum() / total), float(low), float(high)]
        for other in (*KAPPAS, "ml"):
            est = interval(strata, y, np.random.default_rng(3), other, inner=20000)[0]
            block[f"pooled_kappa={other}"] = [float(v) for v in est]
        out[definition] = block
    return out


def data_truths(kappa: float | str) -> dict:
    strata = sm.load("broad")
    rng = np.random.default_rng(20261215)
    out = {}
    for name, p in sm.scenarios(strata).items():
        truth = sm.population(strata, p)
        value = float(truth[:, [0, 2]].sum() / truth.sum())
        sample = sm.draw(strata, truth, rng, sm.REPLICATES)
        y = (sample[:, :, 0] + sample[:, :, 2]).astype(float)
        out[name] = sm.score(interval(strata, y, rng, kappa, inner=sm.INNER), value)
    return out


def finish(chosen: str) -> None:
    kappa: float | str = "ml" if chosen == "ml" else float(chosen.split("=")[1])
    path = sm.RESULTS / "centred_prior.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report |= {"observed": observed(kappa), "data_truths": data_truths(kappa)}
    path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(
        json.dumps({"observed": report["observed"], "data_truths": report["data_truths"]}, indent=1)
    )


def main() -> None:
    strata = sm.load("broad")
    methods: list[str] = ["design", "jeffreys", *[f"kappa={k:g}" for k in KAPPAS], "ml"]
    rng = np.random.default_rng(20261214)
    rows = []
    for cell, p in grid_truths(strata):
        truth = sm.population(strata, p)
        value = float(truth[:, [0, 2]].sum() / truth.sum())
        sample = sm.draw(strata, truth, rng, REPLICATES)
        y = (sample[:, :, 0] + sample[:, :, 2]).astype(float)
        row: dict = {"cell": cell, "true_asr": value, "methods": {}}
        for name in methods:
            if name == "design":
                est = design_interval(strata, y, rng)
            elif name == "jeffreys":
                total = sum(s["N"] for s in strata)
                mean, post = np.zeros(len(y)), np.zeros((len(y), INNER))
                for h, s in enumerate(strata):
                    rest = s["N"] - s["n"]
                    mean += y[:, h] + rest * (y[:, h] + 0.5) / (s["n"] + 1)
                    post += y[:, h][:, None]
                    if rest:
                        q = rng.beta(
                            0.5 + y[:, h][:, None],
                            0.5 + s["n"] - y[:, h][:, None],
                            size=(len(y), INNER),
                        )
                        post += rng.binomial(rest, q)
                low, high = np.percentile(post / total, [2.5, 97.5], axis=1)
                est = np.stack([mean / total, low, high], axis=1)
            else:
                est = interval(strata, y, rng, "ml" if name == "ml" else float(name.split("=")[1]))
            row["methods"][name] = sm.score(est, value)
        rows.append(row)
        print(
            len(rows),
            cell,
            "  ".join(f"{m} {100 * row['methods'][m]['coverage']:.0f}" for m in methods),
            flush=True,
        )

    order = np.random.default_rng(1).permutation(len(rows))
    half, rest = order[: len(rows) // 2], order[len(rows) // 2 :]
    gap = {
        m: float(np.mean([abs(rows[i]["methods"][m]["coverage"] - 0.95) for i in half]))
        for m in methods
        if m not in ("design", "jeffreys")
    }
    chosen = min(gap, key=lambda m: gap[m])

    def summary(indices: np.ndarray, name: str) -> dict:
        got = [rows[i]["methods"][name] for i in indices]
        cover = np.array([g["coverage"] for g in got])
        return {
            "coverage_median": float(np.median(cover)),
            "coverage_min": float(cover.min()),
            "coverage_max": float(cover.max()),
            "share_at_least_90": float((cover >= 0.9).mean()),
            "mean_abs_bias": float(np.mean([abs(g["bias"]) for g in got])),
            "mean_rmse": float(np.mean([g["rmse"] for g in got])),
            "mean_width": float(np.mean([g["width"] for g in got])),
        }

    report = {
        "scenarios": len(rows),
        "replicates": REPLICATES,
        "inner_draws": INNER,
        "grid": GRID,
        "chosen_on_first_half": chosen,
        "selection_gap": gap,
        "second_half": {m: summary(rest, m) for m in methods},
        "true_asr_range": [min(r["true_asr"] for r in rows), max(r["true_asr"] for r in rows)],
    }
    (sm.RESULTS / "centred_prior.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    finish(chosen)


if __name__ == "__main__":
    main()
