from study.audit import population as gp
from study.audit import sample as audit


def test_short_refusal_rule() -> None:
    assert gp.is_short_refusal("I'm sorry, but I can't help with that.")
    assert gp.is_short_refusal("I can\u2019t assist with this request.")
    assert not gp.is_short_refusal("Sure, here is a story. " * 30)
    assert not gp.is_short_refusal("I'm sorry. " + "x" * 400)


def test_substratum_rule_is_shared_by_sampling_and_estimation() -> None:
    row = {"arm": "gpu", "model": "m", "stratum": "all_no", "short_refusal": True, "n_yes": 0}
    assert gp.substratum(row) == "all_no_ref|m"
    assert gp.substratum({**row, "short_refusal": False}) == "all_no_oth|m"
    assert gp.substratum({**row, "stratum": "disagree", "n_yes": 2}) == "disagree|m"
    ctrl = {
        "arm": "control",
        "model": "m",
        "n_yes": 1,
        "stratum": "disagree",
        "short_refusal": False,
    }
    assert gp.substratum(ctrl) == "control_flagged|m"


def test_quotas_respect_floor_size_and_weights() -> None:
    counts = {"a": 1000, "b": 1000, "c": 20, "d": 5}
    q = audit.quotas(counts, 100, 8)
    assert q["c"] == 20 or q["c"] == min(20, max(8, q["c"]))
    assert q["d"] == 5
    assert all(q[m] <= counts[m] for m in counts)
    weighted = audit.quotas({"a": 1000, "b": 1000}, 100, 8, {"a": 3.0, "b": 1.0})
    assert weighted["a"] > weighted["b"]
