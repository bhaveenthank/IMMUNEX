import itertools

import numpy as np
import pytest

from immunex.intelligence.hypotheses import Hypothesis
from immunex.optimization import exhaustive, gira, greedy, risk_ranking
from immunex.optimization.problem import Check


def H(hid, checks, value, kind="UNCONFIRMED_TRANSFER"):
    h = Hypothesis(hid, "INC-1", kind, list(checks), {c: 0 for c in checks})
    h.value = value
    return h


def round1_example():
    checks = {"A12": Check("A12", "COUNT", 4, risk=0.90), "B08": Check("B08", "COUNT", 3, risk=0.55),
              "C04": Check("C04", "COUNT", 5, risk=0.85)}
    hyps = [H("H1", ["A12", "B08"], 0.80), H("H2", ["C04"], 0.65, "LOCAL_QUANTITY_MISMATCH")]
    return checks, hyps


def test_round1_worked_example():
    checks, hyps = round1_example()
    rr = risk_ranking.solve(checks, hyps, 9)
    g = gira.solve(checks, hyps, 9)
    assert set(rr.selected) == {"A12", "C04"} and rr.objective == pytest.approx(0.65) and rr.cost == 9
    assert set(g.selected) == {"A12", "B08"} and g.objective == pytest.approx(0.80) and g.cost == 7
    assert g.status == "OPTIMAL"


def test_budget_and_accessibility():
    checks, hyps = round1_example()
    checks["B08"].accessible = False
    g = gira.solve(checks, hyps, 20)
    assert "B08" not in g.selected
    assert "H1" not in g.covered, "a hypothesis needing a blocked check must stay uncovered"
    assert g.cost <= 20
    assert gira.solve(checks, hyps, 2).selected == []


def test_partial_bundle_gets_nothing():
    checks, hyps = round1_example()
    g = gira.solve(checks, hyps, 4)       # A12 alone fits, but H1 would be incomplete
    assert g.objective == 0.0 and g.selected == []


def test_shared_check_charged_once():
    checks = {c: Check(c, "COUNT", 4) for c in ["A12", "B08", "C04", "D02"]}
    hyps = [H("H1", ["A12", "B08"], 0.5), H("H2", ["B08", "C04"], 0.5), H("H3", ["B08", "D02"], 0.5)]
    g = gira.solve(checks, hyps, 16)
    assert sorted(g.selected) == ["A12", "B08", "C04", "D02"] and g.cost == 16
    assert sorted(g.covered) == ["H1", "H2", "H3"]


def test_done_checks_cost_nothing():
    checks, hyps = round1_example()
    checks["A12"].done = True
    g = gira.solve(checks, hyps, 3)
    assert "H1" in g.covered and g.cost == 3


def _random_instance(rng):
    n = int(rng.integers(3, 12))
    checks = {f"V{i}": Check(f"V{i}", "COUNT", int(rng.integers(2, 6)), accessible=bool(rng.random() > 0.1)) for i in range(n)}
    hyps = []
    for j in range(int(rng.integers(2, 9))):
        k = int(rng.integers(1, 4))
        cs = list(rng.choice(list(checks), size=min(k, n), replace=False))
        hyps.append(H(f"H{j}", cs, float(np.round(rng.uniform(0.05, 1.0), 3))))
    return checks, hyps, int(rng.integers(3, 20))


def test_matches_brute_force_on_random_small_cases():
    rng = np.random.default_rng(42)
    for _ in range(150):
        checks, hyps, budget = _random_instance(rng)
        g = gira.solve(checks, hyps, budget)
        b = exhaustive.solve(checks, hyps, budget)
        assert g.objective == pytest.approx(b.objective, abs=1e-3 * len(hyps)), (checks, hyps, budget)
        assert g.cost <= budget
        assert all(checks[c].accessible for c in g.selected)


def test_greedy_is_feasible_and_never_beats_gira():
    rng = np.random.default_rng(7)
    for _ in range(100):
        checks, hyps, budget = _random_instance(rng)
        gr = greedy.solve(checks, hyps, budget)
        g = gira.solve(checks, hyps, budget)
        assert gr.cost <= budget and all(checks[c].accessible for c in gr.selected)
        assert gr.objective <= g.objective + 1e-3 * len(hyps)


def test_unknown_hypothesis_is_never_optimised():
    checks, hyps = round1_example()
    u = H("HU", [], 0.0, kind="UNKNOWN")
    g = gira.solve(checks, hyps + [u], 9)
    assert "HU" not in g.covered
