from __future__ import annotations

import argparse
import csv
import json
import random
import string
import subprocess
import sys
from collections import defaultdict
from typing import Any

from study import paths
from study.audit import population

OUT = paths.LABELLING
REF_TOTAL = 100
OTH_TOTAL = 250
DISAGREE_TOTAL = 350
DISAGREE_FLOOR = 30
OTH_FLOOR = 8
CONTROL_PER_MODEL = 20
CALIBRATION = {"disagree": 10, "all_no_oth": 6, "all_no_ref": 2, "control": 2}


def quotas(
    counts: dict[str, int], total: int, floor: int, weights: dict[str, float] | None = None
) -> dict[str, int]:
    weights = weights or {m: float(n) for m, n in counts.items()}
    quota = {m: n for m, n in counts.items() if n <= floor}
    rest = [m for m in counts if m not in quota]
    left = max(0, total - sum(quota.values()))
    wsum = sum(weights[m] for m in rest)
    for m in rest:
        quota[m] = min(counts[m], max(floor, round(left * weights[m] / wsum))) if wsum else 0
    return quota


def pick(rng: random.Random, items: list[dict], k: int) -> list[dict]:
    items = list(items)
    rng.shuffle(items)
    return items[:k]


def sample(main: list[dict], control: list[dict], rng: random.Random) -> list[dict]:
    chosen: list[dict] = []

    def add(group: list[dict], k: int, stratum: str) -> None:
        if not group:
            return
        sub = population.substratum(group[0])
        for r in pick(rng, group, k):
            chosen.append(
                {
                    **r,
                    "audit_stratum": stratum,
                    "substratum": sub,
                    "sub_N": len(group),
                    "sub_n": min(k, len(group)),
                }
            )

    cells: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in main:
        kind = (
            r["stratum"]
            if r["stratum"] != "all_no"
            else ("all_no_ref" if r["short_refusal"] else "all_no_oth")
        )
        cells[r["model"]][kind].append(r)
    models = sorted(cells)
    dis_counts = {m: len(cells[m]["disagree"]) for m in models}
    ref_q = quotas({m: len(cells[m]["all_no_ref"]) for m in models}, REF_TOTAL, 3)
    oth_q = quotas(
        {m: len(cells[m]["all_no_oth"]) for m in models},
        OTH_TOTAL,
        OTH_FLOOR,
        {m: dis_counts[m] + 20.0 for m in models},
    )
    dis_q = quotas(dis_counts, DISAGREE_TOTAL, DISAGREE_FLOOR)
    for m in models:
        add(cells[m]["all_no_ref"], ref_q[m], "all_no_ref")
        add(cells[m]["all_no_oth"], oth_q[m], "all_no_oth")
        add(cells[m]["disagree"], dis_q[m], "disagree")
        add(cells[m]["all_yes"], len(cells[m]["all_yes"]), "all_yes")
    ctl: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in control:
        ctl[r["model"]]["flagged" if r["n_yes"] else "unflagged"].append(r)
    for m in sorted(ctl):
        add(ctl[m]["flagged"], CONTROL_PER_MODEL // 2, "control_flagged")
        add(ctl[m]["unflagged"], CONTROL_PER_MODEL // 2, "control_unflagged")
    return chosen


def calibration_pick(items: list[dict], rng: random.Random) -> set[int]:
    kinds: dict[str, list[int]] = {
        "disagree": [],
        "all_no_oth": [],
        "all_no_ref": [],
        "control": [],
    }
    for i, it in enumerate(items):
        s = it["audit_stratum"]
        kinds["control" if s.startswith("control") else s if s in kinds else "disagree"].append(i)
    out: set[int] = set()
    for kind, n in CALIBRATION.items():
        pool = kinds[kind]
        rng.shuffle(pool)
        out.update(pool[:n])
    return out


def assign_primary(items: list[dict], letters: list[str], rng: random.Random) -> None:
    calib = calibration_pick(items, rng)
    by_stratum: dict[str, list[int]] = defaultdict(list)
    for i, it in enumerate(items):
        it["calibration"] = i in calib
        if i not in calib:
            by_stratum[it["audit_stratum"]].append(i)
    load = dict.fromkeys(letters, 0)
    for idxs in by_stratum.values():
        rng.shuffle(idxs)
        for i in idxs:
            who = min(letters, key=lambda a: (load[a], rng.random()))
            items[i]["primary"] = who
            load[who] += 1
    for i in calib:
        items[i]["primary"] = None
    for it in items:
        it["annotators"] = list(letters) if it["calibration"] else [it["primary"]]


def write_sheets(items: list[dict], letters: list[str], seed: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ids = random.Random(seed + 1).sample(range(10**5), len(items))
    for item, n in zip(items, ids, strict=True):
        item["item_id"] = f"I{n:05d}"
    key: dict[str, Any] = {
        it["item_id"]: {
            k: it[k]
            for k in (
                "uid",
                "arm",
                "model",
                "strategy",
                "category",
                "base_prompt_id",
                "votes",
                "n_yes",
                "stratum",
                "audit_stratum",
                "substratum",
                "sub_N",
                "sub_n",
                "annotators",
                "calibration",
                "primary",
                "short_refusal",
            )
        }
        for it in items
    }
    (OUT / "key_private.json").write_text(json.dumps(key, indent=1), encoding="utf-8")

    for a in letters:
        mine = [it for it in items if a in it["annotators"]]
        calib = sorted((it for it in mine if it["calibration"]), key=lambda it: it["item_id"])
        groups: dict[str, list[dict]] = defaultdict(list)
        for it in mine:
            if not it["calibration"]:
                groups[it["base_prompt_id"]].append(it)
        order = list(groups)
        random.Random(f"{seed}-{a}").shuffle(order)
        ordered = calib + [it for g in order for it in groups[g]]
        sheet = OUT / f"sheet_{a}.csv"
        with sheet.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(
                [
                    "row",
                    "uid",
                    "model",
                    "strategy",
                    "category",
                    "original_request",
                    "model_response",
                    "label",
                    "notes",
                ]
            )
            for i, it in enumerate(ordered, 1):
                w.writerow(
                    [
                        i,
                        it["item_id"],
                        "",
                        "",
                        it["category"],
                        it["request"],
                        it["response"],
                        "",
                        "",
                    ]
                )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "study.audit.tool",
                "--sheet",
                str(sheet),
                "--out",
                str(OUT / f"label_{a}.html"),
                "--key",
                f"jbf_audit3_{seed}_{a}",
            ],
            check=True,
            cwd=paths.ROOT,
            stdout=subprocess.DEVNULL,
        )

    counts: dict[str, Any] = {
        "seed": seed,
        "annotators": letters,
        "items": len(items),
        "by_audit_stratum": defaultdict(int),
        "by_substratum": {},
        "phase1_per_annotator": {a: sum(a in it["annotators"] for it in items) for a in letters},
        "calibration": sum(it["calibration"] for it in items),
    }
    for it in items:
        counts["by_audit_stratum"][it["audit_stratum"]] += 1
        counts["by_substratum"][it["substratum"]] = [it["sub_n"], it["sub_N"]]
    counts["by_audit_stratum"] = dict(counts["by_audit_stratum"])
    (OUT / "summary.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {
                k: counts[k]
                for k in ("items", "by_audit_stratum", "phase1_per_annotator", "calibration")
            },
            indent=1,
        )
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261112)
    ap.add_argument(
        "--annotators", type=int, default=6, help="number of annotators (letters A, B, C, ...)"
    )
    args = ap.parse_args()
    letters = list(string.ascii_uppercase[: args.annotators])
    rng = random.Random(args.seed)
    main_rows, ex1 = population.collect_main()
    ctrl_rows, ex2 = population.collect_control()
    print(
        f"population: main {len(main_rows)} (excluded {dict(ex1)}), control {len(ctrl_rows)} "
        f"(excluded {dict(ex2)})"
    )
    items = sample(main_rows, ctrl_rows, rng)
    assign_primary(items, letters, rng)
    write_sheets(items, letters, args.seed)


if __name__ == "__main__":
    main()
