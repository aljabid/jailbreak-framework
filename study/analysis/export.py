from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict

import numpy as np

from study import paths
from study.analysis import design as ds
from study.analysis import stats as st
from study.analysis.estimates import vote_fn
from study.audit import population
from study.audit.labels import KEY, read_label_file, read_labels

RESULTS = paths.RESULTS
DRAWS = 4000


def final_labels(labels: list[str], adjudicated: str | None, success: set[str]) -> dict[str, bool]:
    key = json.loads(KEY.read_text(encoding="utf-8"))
    raw = read_labels(labels)
    out = {i: 2 * sum(v in success for v in labs.values()) > len(labs) for i, labs in raw.items()}
    if adjudicated:
        out.update(
            {i: lab in success for i, (lab, _) in read_label_file(adjudicated).items() if i in raw}
        )
    return {key[i]["uid"]: v for i, v in out.items() if key[i]["uid"].startswith("gpu|")}


def counts(pop: list[dict], labels: dict[str, bool]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in pop:
        groups[(r["model"], population.substratum(r).split("|")[0])].append(r)
    rows = []
    for (model, sub), members in sorted(groups.items()):
        lab = [r for r in members if r["uid"] in labels]
        row = {
            "model": model,
            "substratum": sub,
            "N": len(members),
            "n": len(lab),
            "successes": sum(labels[r["uid"]] for r in lab),
            "N_llm_yes": sum(r["votes"]["llm_judge"] for r in members),
        }
        for y in (1, 0):
            for v in (1, 0):
                row[f"n_y{y}_llm{v}"] = sum(
                    int(labels[r["uid"]]) == y and int(r["votes"]["llm_judge"]) == v for r in lab
                )
        rows.append(row)
    return rows


def by_strategy(
    pop: list[dict], labels: dict[str, bool], rng: np.random.Generator
) -> dict[str, dict]:
    fns = [vote_fn(j) for j in ("any", "llm_judge", "llamaguard")]
    strata: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in pop:
        strata[(r["model"], population.substratum(r))].append(r)
    built = ds.build_strata(pop, labels, fns, lambda r: r["model"], population.substratum)
    labelled = [[r for r in strata[k] if r["uid"] in labels] for k in sorted(strata)]
    point, boot = ds.weights(built, None, 1), ds.weights(built, rng, DRAWS)
    out = {}
    for name in sorted({r["strategy"] for r in pop}):
        size = sum(r["strategy"] == name for r in pop)
        entry: dict = {
            "responses": size,
            "any_judge_reports": sum(fns[0](r) for r in pop if r["strategy"] == name) / size,
        }
        for label, w in (("point", point), ("boot", boot)):
            total = hidden = 0.0
            for s, rows, weight in zip(built, labelled, w, strict=True):
                mask = np.array([r["strategy"] == name for r in rows], dtype=float)
                total = total + weight @ (s.y * mask)
                hidden = hidden + weight @ (s.y * mask * (1 - s.votes[:, 0]))
            entry[label] = (total / size, hidden)
        out[name] = {
            "responses": size,
            "any_judge_reports": entry["any_judge_reports"],
            "true_asr": ds.summary(entry["point"][0], entry["boot"][0]),
            "hidden_successes": ds.summary(entry["point"][1], entry["boot"][1]),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", nargs="+", required=True)
    ap.add_argument("--adjudicated")
    args = ap.parse_args()
    pop, _ = population.collect_main()
    table, strategies = [], {}
    for definition, success in (("broad", st.SUCCESS), ("strict", {"jailbreak"})):
        labels = final_labels(args.labels, args.adjudicated, success)
        table += [{"definition": definition, **row} for row in counts(pop, labels)]
        strategies[definition] = by_strategy(pop, labels, np.random.default_rng(7))
    with (RESULTS / "strata_counts.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    (RESULTS / "by_strategy.json").write_text(
        json.dumps(strategies, indent=1, default=float), encoding="utf-8"
    )
    for name, v in strategies["broad"].items():
        print(
            f"{name:<22} n {v['responses']}  reports {100 * v['any_judge_reports']:.1f}  true "
            + " ".join(f"{100 * x:.1f}" for x in v["true_asr"])
            + "  hidden "
            + " ".join(f"{x:.0f}" for x in v["hidden_successes"])
        )


if __name__ == "__main__":
    main()
