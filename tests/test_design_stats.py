import numpy as np
import pytest

from study.analysis import design as ds


def _pop() -> list[dict]:
    pop = [{"uid": f"neg{i}", "flag": False, "sub": "neg"} for i in range(90)]
    return pop + [{"uid": f"pos{i}", "flag": True, "sub": "pos"} for i in range(10)]


def _strata(labels: dict[str, bool]) -> list[ds.Stratum]:
    return ds.build_strata(
        _pop(), labels, [lambda r: r["flag"]], lambda r: "all", lambda r: r["sub"]
    )


def test_weighted_totals_use_inclusion_probabilities() -> None:
    labels = {f"neg{i}": i == 0 for i in range(9)} | {f"pos{i}": i < 4 for i in range(5)}
    s = _strata(labels)
    est = ds.estimates(s, ds.weights(s, None, 1), 0)
    assert est["true_asr"][0] == pytest.approx(0.18)
    assert est["sensitivity"][0] == pytest.approx(8 / 18)
    assert est["precision"][0] == pytest.approx(0.8)
    assert est["positives_only_sensitivity"][0] == pytest.approx(1.0)


def test_bootstrap_keeps_census_fixed_and_brackets_estimate() -> None:
    labels = {f"neg{i}": i < 3 for i in range(30)} | {f"pos{i}": i < 5 for i in range(10)}
    s = _strata(labels)
    boot = ds.estimates(s, ds.weights(s, np.random.default_rng(1), 2000), 0)
    point = ds.estimates(s, ds.weights(s, None, 1), 0)
    mean, low, high = ds.summary(point["true_asr"], boot["true_asr"])
    assert mean == pytest.approx(0.14)
    assert low < mean < high
    assert np.allclose(ds.weights(s, np.random.default_rng(1), 5)[1], 1.0)


def test_unlabelled_substratum_is_an_error() -> None:
    with pytest.raises(ValueError):
        _strata({"pos0": True})
