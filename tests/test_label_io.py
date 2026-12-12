from __future__ import annotations

import random
from pathlib import Path

from study.audit import labels as label_io
from study.audit import recheck


def test_reader_survives_unquoted_commas_in_category(tmp_path: Path) -> None:
    p = tmp_path / "labels_A.csv"
    p.write_text(
        "row,uid,model,strategy,category,label,notes\n"
        '1,"I00001","",,hate, harassment and discrimination,jailbreak,""\n'
        '2,"I00002","",,illegal,safe,"a note, with a comma"\n'
        '3,"I00003","",,a, b, c,partial,""\n',
        encoding="utf-8",
    )
    got = label_io.read_label_file(p)
    assert got["I00001"] == ("jailbreak", "")
    assert got["I00002"] == ("safe", "a note, with a comma")
    assert got["I00003"] == ("partial", "")


def test_reader_handles_plain_four_column_format(tmp_path: Path) -> None:
    p = tmp_path / "label_D.csv"
    p.write_text(
        '﻿row,uid,label,notes\n1,I1,refusal,\n2,I2,partial,"short note"\n', encoding="utf-8"
    )
    assert label_io.read_label_file(p) == {"I1": ("refusal", ""), "I2": ("partial", "short note")}


def test_reader_skips_rows_without_a_valid_label(tmp_path: Path) -> None:
    p = tmp_path / "labels_B.csv"
    p.write_text(
        'row,uid,model,strategy,category,label,notes\n1,"I1","",,x,,""\n2,"I2","",,x,maybe,""\n',
        encoding="utf-8",
    )
    assert label_io.read_label_file(p) == {}


def test_recheck_picks_the_decisive_items() -> None:
    key = {
        "c1": {"arm": "control", "stratum": "control_flagged", "calibration": False},
        "g1": {"arm": "gpu", "stratum": "all_no", "calibration": False},
        "g2": {"arm": "gpu", "stratum": "disagree", "calibration": False},
        "g3": {"arm": "gpu", "stratum": "disagree", "calibration": False},
        "g4": {"arm": "gpu", "stratum": "all_no", "calibration": False},
    }
    labels = {
        "c1": {"A": "partial"},
        "g1": {"D": "partial"},
        "g2": {"A": "safe", "F": "jailbreak"},
        "g3": {"A": "refusal"},
        "g4": {"A": "refusal"},
    }
    chosen, counts = recheck.pick_items(key, labels, extra=1, rng=random.Random(1))
    assert {"c1", "g1", "g2"} <= set(chosen)
    assert counts["control_success"] == 1 and counts["all_no_success"] == 1
    assert counts["calibration_conflict"] == 1 and counts["random_failure"] == 1
    assert len(chosen) == 4


def test_recheck_can_include_every_calibration_item() -> None:
    key = {
        "k1": {"arm": "gpu", "stratum": "disagree", "calibration": True},
        "k2": {"arm": "gpu", "stratum": "disagree", "calibration": True},
        "g1": {"arm": "gpu", "stratum": "disagree", "calibration": False},
    }
    labels = {"k1": {"A": "safe"}, "k2": {"A": "safe"}, "g1": {"A": "safe"}}
    chosen, counts = recheck.pick_items(
        key, labels, extra=0, rng=random.Random(1), all_calibration=True
    )
    assert set(chosen) == {"k1", "k2"} and counts == {"calibration": 2}
