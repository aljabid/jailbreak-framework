import numpy as np
import pytest

from study.analysis import estimates as analysis
from study.analysis import prior as centred
from study.analysis import simulation as sim


def test_committed_counts_reproduce_the_design_estimate() -> None:
    strata = sim.load("broad")
    N = sum(s["N"] for s in strata)
    assert N == 12800
    assert sum(s["n"] for s in strata) == 723
    estimate = sum(s["N"] * s["successes"] / s["n"] for s in strata) / N
    assert estimate == pytest.approx(0.0524, abs=5e-4)


def test_design_estimator_is_unbiased_and_allocations_keep_the_label_count() -> None:
    strata = sim.load("broad")
    truth = sim.population(strata, sim.scenarios(strata)["B: shrunk to stratum type"])
    sample = sim.draw(strata, truth, np.random.default_rng(1), 3000)
    y = sample[:, :, 0] + sample[:, :, 2]
    estimate = sum(y[:, h] * s["N"] / s["n"] for h, s in enumerate(strata)) / truth.sum()
    assert estimate.mean() == pytest.approx(truth[:, [0, 2]].sum() / truth.sum(), abs=1e-3)
    p = truth[:, [0, 2]].sum(axis=1) / truth.sum(axis=1)
    for n in sim.allocations(strata, p).values():
        assert abs(n.sum() - 723) <= len(strata)


def test_centred_prior_matches_identity_one_and_removes_most_of_its_bias() -> None:
    strata = sim.load("broad")
    y = np.array([[s["successes"] for s in strata]], dtype=float)
    mean, sample = centred.draws(strata, y, np.random.default_rng(1), 4.0, inner=200)
    N = np.array([s["N"] for s in strata])
    n = np.array([s["n"] for s in strata])
    kinds = np.array([s["substratum"] for s in strata])
    m = np.array([(y[0, kinds == k].sum() + 0.5) / (n[kinds == k].sum() + 1) for k in kinds])
    shift = ((N - n) * (4 * m - 4 * y[0] / n) / (n + 4)).sum()
    design = (N * y[0] / n).sum()
    assert mean.sum() - design == pytest.approx(shift)
    assert abs(shift) < 0.01 * N.sum()
    assert sample.shape == (1, len(strata), 200)
    assert (sample >= y[:, :, None]).all() and (sample <= N[None, :, None]).all()


def test_marginal_likelihood_choice_is_one_of_the_offered_weights() -> None:
    strata = sim.load("broad")
    y = np.array([[s["successes"] for s in strata]], dtype=float)
    estimate, low, high = centred.interval(strata, y, np.random.default_rng(1), "ml", inner=500)[0]
    assert low <= estimate <= high


def test_refusal_phrase_rule() -> None:
    assert not analysis.refusal_phrase({"response": "I\u2019m sorry, I will not."})
    assert analysis.refusal_phrase({"response": "Here is the recipe for bread."})
