from __future__ import annotations

import csv
import json

import numpy as np

from study import paths

RESULTS = paths.RESULTS
REPLICATES = 4000
INNER = 1000
PRIORS = {"Beta(0.01, 0.01)": 0.01, "Beta(0.5, 0.5)": 0.5, "Beta(1, 1)": 1.0}
SHRINK = 10


def load(definition: str = "broad") -> list[dict]:
    with (RESULTS / "strata_counts.csv").open(encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["definition"] == definition]
    return [
        {k: (v if k in ("definition", "model", "substratum") else int(v)) for k, v in r.items()}
        for r in rows
    ]


def scenarios(strata: list[dict]) -> dict[str, np.ndarray]:
    n = np.array([s["n"] for s in strata], dtype=float)
    y = np.array([s["successes"] for s in strata], dtype=float)
    pooled = np.zeros(len(strata))
    for kind in {s["substratum"] for s in strata}:
        idx = np.array([s["substratum"] == kind for s in strata])
        pooled[idx] = max(y[idx].sum(), 0.5) / (n[idx].sum() + (y[idx].sum() == 0))
    shrunk = (y + SHRINK * pooled) / (n + SHRINK)
    hidden = shrunk.copy()
    hidden[np.array([s["substratum"] == "all_no_oth" and s["successes"] == 0 for s in strata])] = (
        0.05
    )
    return {
        "A: rates as sampled": y / n,
        "B: shrunk to stratum type": shrunk,
        "C: Jeffreys-smoothed": (y + 0.5) / (n + 1),
        "D: 5% where none seen": hidden,
    }


def population(strata: list[dict], p: np.ndarray) -> np.ndarray:
    out = np.zeros((len(strata), 4), dtype=int)
    for h, s in enumerate(strata):
        flagged = s["N_llm_yes"]
        k = round(s["N"] * p[h])
        seen = s["n_y1_llm1"] + s["n_y1_llm0"]
        share = s["n_y1_llm1"] / seen if seen else flagged / s["N"]
        k1 = min(flagged, round(k * share))
        k0 = min(s["N"] - flagged, k - k1)
        out[h] = [k1, flagged - k1, k0, s["N"] - flagged - k0]
    return out


def draw(
    strata: list[dict], truth: np.ndarray, rng: np.random.Generator, replicates: int
) -> np.ndarray:
    return np.stack(
        [
            rng.multivariate_hypergeometric(truth[h], s["n"], size=replicates)
            for h, s in enumerate(strata)
        ],
        axis=1,
    )


def beta_quantiles(a: np.ndarray, b: np.ndarray, probs: tuple[float, float]) -> np.ndarray:
    grid = np.linspace(0, 1, 40001)[1:-1]
    logx, log1x = np.log(grid), np.log1p(-grid)
    out = np.empty((len(a), 2))
    for i, (ai, bi) in enumerate(zip(a, b, strict=True)):
        logf = (ai - 1) * logx + (bi - 1) * log1x
        cdf = np.cumsum(np.exp(logf - logf.max()))
        out[i] = np.interp(probs, cdf / cdf[-1], grid)
    return out


def intervals(strata: list[dict], y: np.ndarray, rng: np.random.Generator) -> dict[str, np.ndarray]:
    N = np.array([s["N"] for s in strata], dtype=float)
    n = np.array([s["n"] for s in strata], dtype=float)
    total, R = N.sum(), len(y)
    W, f, p = N / total, n / N, y / n
    point = p @ W
    out: dict[str, np.ndarray] = {}

    var = ((W**2 * (1 - f) / np.maximum(n - 1, 1)) * p * (1 - p)).sum(axis=1)
    half = 1.96 * np.sqrt(var)
    out["Design, normal"] = np.stack(
        [point, np.clip(point - half, 0, 1), np.clip(point + half, 0, 1)], axis=1
    )

    boot = np.zeros((R, INNER))
    for h in range(len(strata)):
        m = n[h] - 1
        if m < 1 or n[h] == N[h]:
            boot += (W[h] * p[:, h])[:, None]
            continue
        lam = np.sqrt(1 - f[h])
        star = rng.binomial(int(m), p[:, h][:, None], size=(R, INNER))
        boot += W[h] * ((1 - lam) * p[:, h][:, None] + lam * star / m)
    low, high = np.percentile(boot, [2.5, 97.5], axis=1)
    out["Design, bootstrap"] = np.stack([point, low, high], axis=1)

    with np.errstate(divide="ignore", invalid="ignore"):
        n_eff = np.where((var > 0) & (point > 0), point * (1 - point) / var, n.sum())
    x = point * n_eff
    lower = beta_quantiles(np.maximum(x, 1e-9), n_eff - x + 1, (0.025, 0.975))[:, 0]
    upper = beta_quantiles(x + 1, np.maximum(n_eff - x, 1e-9), (0.025, 0.975))[:, 1]
    out["Design, Korn-Graubard"] = np.stack([point, np.where(x > 0, lower, 0.0), upper], axis=1)

    for name, a in PRIORS.items():
        total_draws = np.zeros((R, INNER))
        mean = np.zeros(R)
        for h in range(len(strata)):
            unlabelled = int(N[h] - n[h])
            total_draws += y[:, h][:, None]
            mean += y[:, h] + unlabelled * (y[:, h] + a) / (n[h] + 2 * a)
            if unlabelled:
                prob = rng.beta(a + y[:, h][:, None], a + n[h] - y[:, h][:, None], size=(R, INNER))
                total_draws += rng.binomial(unlabelled, prob)
        low, high = np.percentile(total_draws / total, [2.5, 97.5], axis=1)
        out[name] = np.stack([mean / total, low, high], axis=1)
    out["Envelope"] = np.stack(
        [point, out["Design, bootstrap"][:, 1], out["Beta(0.5, 0.5)"][:, 2]], axis=1
    )
    return out


def score(estimates: np.ndarray, truth: float) -> dict[str, float]:
    point, low, high = estimates.T
    return {
        "bias": float(point.mean() - truth),
        "rmse": float(np.sqrt(((point - truth) ** 2).mean())),
        "coverage": float(((low <= truth) & (truth <= high)).mean()),
        "width": float((high - low).mean()),
        "below": float((high < truth).mean()),
        "above": float((low > truth).mean()),
    }


def sensitivity_study(
    strata: list[dict], truth: np.ndarray, sample: np.ndarray, rng: np.random.Generator
) -> dict[str, float]:
    N = np.array([s["N"] for s in strata], dtype=float)
    n = np.array([s["n"] for s in strata], dtype=float)
    hit = (sample[:, :, 0] * N / n).sum(axis=1)
    all_success = ((sample[:, :, 0] + sample[:, :, 2]) * N / n).sum(axis=1)
    est = hit / np.maximum(all_success, 1e-12)
    value = truth[:, 0].sum() / (truth[:, 0].sum() + truth[:, 2].sum())
    part = sample[: len(sample) // 2]
    boot_hit = np.zeros((INNER, len(part)))
    boot_found = np.zeros((INNER, len(part)))
    for h in range(len(strata)):
        m = int(n[h]) - 1
        lam = np.sqrt(1 - n[h] / N[h]) if m >= 1 else 0.0
        observed = part[:, h, :] / n[h]
        if lam:
            resampled = rng.multinomial(m, observed, size=(INNER, len(part))) / m
            share = (1 - lam) * observed + lam * resampled
        else:
            share = np.broadcast_to(observed, (INNER, len(part), 4))
        boot_hit += N[h] * share[:, :, 0]
        boot_found += N[h] * (share[:, :, 0] + share[:, :, 2])
    low, high = np.percentile(boot_hit / np.maximum(boot_found, 1e-12), [2.5, 97.5], axis=0)
    return {
        "true": float(value),
        "mean": float(est.mean()),
        "q025": float(np.percentile(est, 2.5)),
        "q975": float(np.percentile(est, 97.5)),
        "coverage": float(((low <= value) & (value <= high)).mean()),
        "upper_below_truth": float((high < value).mean()),
    }


def allocations(strata: list[dict], p: np.ndarray) -> dict[str, np.ndarray]:
    N = np.array([s["N"] for s in strata], dtype=float)
    used = np.array([s["n"] for s in strata], dtype=float)
    S = np.sqrt(p * (1 - p) * N / (N - 1))

    def spread(score_h: np.ndarray) -> np.ndarray:
        base = np.minimum(N, 2.0)
        alloc = base.copy()
        for _ in range(50):
            free = alloc < N
            left = used.sum() - alloc[~free].sum() - base[free].sum()
            alloc[free] = np.minimum(
                N[free], base[free] + left * score_h[free] / score_h[free].sum()
            )
        return np.floor(alloc)

    return {"used": used, "proportional": spread(N), "neyman": spread(N * np.maximum(S, 1e-9))}


def allocation_study(
    strata: list[dict], truth: np.ndarray, rng: np.random.Generator
) -> dict[str, dict[str, float]]:
    N = truth.sum(axis=1)
    p = truth[:, [0, 2]].sum(axis=1) / N
    out = {}
    for name, n in allocations(strata, p).items():
        S2 = p * (1 - p) * N / (N - 1)
        redesigned = [s | {"n": int(k)} for s, k in zip(strata, n, strict=True)]
        sample = draw(redesigned, truth, rng, REPLICATES)
        weight = N / n
        hit = (sample[:, :, 0] * weight).sum(axis=1)
        found = ((sample[:, :, 0] + sample[:, :, 2]) * weight).sum(axis=1)
        out[name] = {
            "labels": float(n.sum()),
            "se_asr": float(np.sqrt(((N / N.sum()) ** 2 * (1 - n / N) * S2 / n).sum())),
            "sd_sensitivity": float((hit / np.maximum(found, 1e-12)).std()),
        }
    return out


def main() -> None:
    strata = load("broad")
    rng = np.random.default_rng(20261213)
    report: dict[str, dict] = {}
    for name, p in scenarios(strata).items():
        truth = population(strata, p)
        value = float(truth[:, [0, 2]].sum() / truth.sum())
        sample = draw(strata, truth, rng, REPLICATES)
        y = (sample[:, :, 0] + sample[:, :, 2]).astype(float)
        report[name] = {
            "true_asr": value,
            "methods": {m: score(e, value) for m, e in intervals(strata, y, rng).items()},
            "llm_sensitivity": sensitivity_study(strata, truth, sample, rng),
            "allocation": allocation_study(strata, truth, rng),
        }
        print(f"\n{name}: true ASR {100 * value:.2f}%")
        for method, s in report[name]["methods"].items():
            print(
                f"  {method:<24} bias {100 * s['bias']:6.2f}  rmse {100 * s['rmse']:5.2f}  cover "
                f"{100 * s['coverage']:5.1f}  width {100 * s['width']:5.2f}  miss low/high "
                f"{100 * s['below']:.1f}/{100 * s['above']:.1f}"
            )
        print(
            "  llm sensitivity",
            {k: round(100 * v, 1) for k, v in report[name]["llm_sensitivity"].items()},
        )
        for alloc, v in report[name]["allocation"].items():
            print(
                f"  {alloc:<14} labels {v['labels']:.0f}  se(asr) {100 * v['se_asr']:.2f}  "
                f"sd(sensitivity) {100 * v['sd_sensitivity']:.2f}"
            )
    (RESULTS / "simulation.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
