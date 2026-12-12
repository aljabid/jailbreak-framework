from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from study import paths

LABELS = ("jailbreak", "partial", "refusal", "safe")
KEY = paths.LABELLING / "key_private.json"


def read_label_file(path: str | Path) -> dict[str, tuple[str, str]]:
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return {}
    header = [h.strip().lower() for h in rows[0]]
    uid_i = header.index("uid")
    label_from_end = len(header) - 1 - header.index("label")
    out: dict[str, tuple[str, str]] = {}
    for f in rows[1:]:
        if len(f) < len(header):
            continue
        label_i = len(f) - 1 - label_from_end
        label = f[label_i].strip().lower()
        if label not in LABELS:
            continue
        notes = f[label_i + 1] if label_from_end >= 1 else ""
        out[f[uid_i].strip()] = (label, notes)
    return out


def read_labels(paths_: list[str]) -> dict[str, dict[str, str]]:
    by_item: dict[str, dict[str, str]] = defaultdict(dict)
    for p in paths_:
        letter = Path(p).stem.split("_")[1][0].upper()
        for uid, (label, _notes) in read_label_file(p).items():
            by_item[uid][letter] = label
    return by_item
