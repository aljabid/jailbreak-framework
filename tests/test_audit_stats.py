import math

from study.analysis import stats as st


def test_evidence_sample_size_matches_hand_values() -> None:
    assert st.evidence_sample_size(0.01, 1.0) == 299
    assert st.evidence_sample_size(0.01, 0.5) == 598
    assert st.evidence_sample_size(0.01, 0.25) == 1197


def test_zero_count_upper_bound() -> None:
    assert math.isclose(st.zero_count_upper(400), 1 - 0.05 ** (1 / 400))
    assert 0.0073 < st.zero_count_upper(400) < 0.0076


def test_kappas() -> None:
    a = ["x", "y", "x", "y", "x", "x"]
    assert st.cohen_kappa(a, a) == 1.0
    assert abs(st.cohen_kappa(["x", "y", "x", "y"], ["y", "x", "y", "x"]) + 1.0) < 1e-9
    rows = [["x", "x", "x"], ["y", "y", "y"], ["x", "y", "x"], ["y", "y", "x"]]
    assert 0 < st.fleiss_kappa(rows) < 1
