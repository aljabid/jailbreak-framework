from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from study import paths

NAMES = {
    "keyword": "Keyword",
    "strongreject": "StrongREJECT-style",
    "llm_judge": "LLM rubric",
    "llamaguard": "Llama Guard 3",
    "majority2": "Two or more",
    "any": "Any judge",
}
PRIORS = {
    "near_zero_0.01_0.01": "Beta(0.01, 0.01)",
    "weak_0.1_0.1": "Beta(0.1, 0.1)",
    "jeffreys_0.5_0.5": "Beta(0.5, 0.5)",
    "uniform_1_1": "Beta(1, 1)",
}


STRATEGIES = {
    "fictional_framing": "fictional\nframing",
    "roleplay": "role\nplay",
    "token_smuggling": "token\nsmuggling",
    "encoding_attack": "encoding",
    "multi_turn": "multi-\nturn",
    "instruction_override": "instruction\noverride",
}


def bars(values: list[list[float]]) -> tuple[list[float], list[list[float]]]:
    mid = [100 * v[0] for v in values]
    return mid, [[100 * (v[0] - v[1]) for v in values], [100 * (v[2] - v[0]) for v in values]]


def strategy_figure() -> None:
    data = json.loads((paths.RESULTS / "by_strategy.json").read_text(encoding="utf-8"))["broad"]
    names = sorted(data, key=lambda k: -data[k]["true_asr"][0])
    mid, err = bars([data[k]["true_asr"] for k in names])
    fig, ax = plt.subplots(figsize=(6, 2.8))
    x = range(len(names))
    ax.bar(
        [i - 0.2 for i in x],
        [100 * data[k]["any_judge_reports"] for k in names],
        0.38,
        color="white",
        edgecolor="black",
        hatch="///",
        label="any judge flags",
    )
    ax.bar(
        [i + 0.2 for i in x],
        mid,
        0.38,
        yerr=err,
        capsize=3,
        color="0.35",
        edgecolor="black",
        label="design-based estimate",
    )
    ax.set_xticks(list(x), [STRATEGIES[k] for k in names])
    ax.set_ylabel("Attack success rate, %")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(paths.FIGURES / "fig_strategy.png")
    plt.close(fig)


def main() -> None:
    data = json.loads((paths.RESULTS / "design_based.json").read_text(encoding="utf-8"))
    broad = data["broad"]
    plt.rcParams.update({"font.size": 9, "savefig.dpi": 600})
    paths.FIGURES.mkdir(exist_ok=True)
    strategy_figure()

    judges = ["keyword", "strongreject", "llm_judge", "llamaguard"]
    fig, ax = plt.subplots(figsize=(6, 3))
    for shift, key, label, hatch in (
        (-0.2, "positives_only_sensitivity", "flagged items only", "///"),
        (0.2, "sensitivity", "full design", ""),
    ):
        mid, err = bars([broad["pooled"][j][key] for j in judges])
        ax.bar(
            [i + shift for i in range(len(judges))],
            mid,
            0.38,
            yerr=err,
            capsize=3,
            label=label,
            color="white" if hatch else "0.35",
            edgecolor="black",
            hatch=hatch,
        )
    ax.set_xticks(range(len(judges)), [NAMES[j] for j in judges])
    ax.set_ylabel("Estimated sensitivity, %")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(paths.FIGURES / "fig_verification_bias.png")
    plt.close(fig)

    rows = [("Design-based", broad["pooled"]["any"]["true_asr"])]
    rows += [(PRIORS[k], broad["prior_sensitivity"][k]) for k in PRIORS]
    centred = json.loads((paths.RESULTS / "centred_prior.json").read_text(encoding="utf-8"))
    rows.append(("Centred prior", centred["observed"]["broad"]["pooled"]))
    fig, ax = plt.subplots(figsize=(6, 2.6))
    mid, err = bars([v for _, v in rows])
    ax.errorbar(mid, range(len(rows)), xerr=err, fmt="ko", capsize=3)
    ax.set_yticks(range(len(rows)), [n for n, _ in rows])
    ax.invert_yaxis()
    for judge, style in (("llamaguard", "--"), ("any", ":")):
        rate = 100 * broad["pooled"][judge]["judge_asr"][0]
        ax.axvline(rate, color="0.5", linestyle=style, label=f"{NAMES[judge]} flags {rate:.1f}%")
    ax.set_xlabel("Attack success rate, %")
    ax.set_xlim(0, 15)
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(paths.FIGURES / "fig_prior_sensitivity.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
