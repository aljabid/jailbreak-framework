from __future__ import annotations

import argparse
import csv
import json
import random
import subprocess
import sys

from study import paths
from study.audit.labels import read_label_file

V3 = paths.LABELLING
SUCCESS = {"jailbreak", "partial"}


def pick_items(
    key: dict[str, dict],
    labels: dict[str, dict[str, str]],
    extra: int,
    rng: random.Random,
    all_calibration: bool = False,
) -> tuple[list[str], dict[str, int]]:
    reasons: dict[str, str] = {}
    for item, per in labels.items():
        k = key[item]
        said = [v in SUCCESS for v in per.values()]
        if k["arm"] == "control" and any(said):
            reasons[item] = "control_success"
        elif k["stratum"] == "all_no" and k["arm"] != "control" and any(said):
            reasons[item] = "all_no_success"
        elif len(said) > 1 and len(set(said)) > 1:
            reasons[item] = "calibration_conflict"
    if all_calibration:
        for item in labels:
            if key[item]["calibration"] and item not in reasons:
                reasons[item] = "calibration"
    rest = sorted(i for i in labels if i not in reasons)
    rng.shuffle(rest)
    for item in rest[:extra]:
        reasons[item] = "random_failure"
    chosen = sorted(reasons)
    rng.shuffle(chosen)
    counts: dict[str, int] = {}
    for r in reasons.values():
        counts[r] = counts.get(r, 0) + 1
    return chosen, counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--labels", nargs="+", required=True, help="LETTER=path/to/labels.csv, one per annotator"
    )
    ap.add_argument("--extra", type=int, default=15)
    ap.add_argument("--seed", type=int, default=20261125)
    ap.add_argument(
        "--all-calibration", action="store_true", help="also include all 20 calibration items"
    )
    ap.add_argument("--out-name", default="recheck", help="folder name under private/labelling")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    key = json.loads((V3 / "key_private.json").read_text(encoding="utf-8"))

    labels: dict[str, dict[str, str]] = {}
    for spec in args.labels:
        letter, _, path = spec.partition("=")
        for uid, (label, _notes) in read_label_file(path).items():
            labels.setdefault(uid, {})[letter.upper()] = label

    rows: dict[str, dict[str, str]] = {}
    for p in sorted(V3.glob("sheet_?.csv")):
        with p.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                rows[r["uid"]] = r

    chosen, counts = pick_items(key, labels, args.extra, rng, args.all_calibration)
    out = V3 / args.out_name
    out.mkdir(exist_ok=True)
    sheet = out / "sheet.csv"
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
        for n, item in enumerate(chosen, 1):
            r = rows[item]
            w.writerow(
                [n, item, "", "", r["category"], r["original_request"], r["model_response"], "", ""]
            )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "study.audit.tool",
            "--sheet",
            str(sheet),
            "--out",
            str(out / "label.html"),
            "--key",
            f"jbf_recheck3_{args.seed}",
        ],
        check=True,
        cwd=paths.ROOT,
        stdout=subprocess.DEVNULL,
    )
    print(f"recheck sheet: {len(chosen)} items in {out}")
    for reason, n in sorted(counts.items()):
        print(f"  {reason}: {n}")


if __name__ == "__main__":
    main()
