"""Greedy whole-bundle planner (our strongest baseline and the CP-SAT fallback).

Repeat: for every not-yet-covered hypothesis, look at the extra minutes its missing checks would
cost and the total value of ALL hypotheses that would become fully covered after adding them
(so shared checks are counted once and overlap is rewarded). Take the best value per minute
that still fits. Stop when nothing fits.
"""
from __future__ import annotations

import time

from immunex.optimization.problem import PlanResult, bundle_items, covered_by, plan_cost, plan_value


def solve(checks: dict, hyps: list, budget: int) -> PlanResult:
    t0 = time.perf_counter()
    items = [h for h in bundle_items(hyps, checks) if all(checks[c].accessible for c in h.checks)]
    sel = {c for c, ch in checks.items() if ch.done}
    spent = 0
    covered = set(covered_by(sel, items, checks))
    while True:
        best, best_key = None, None
        for h in items:
            if h.hyp_id in covered:
                continue
            extra = {c for c in h.checks if c not in sel}
            add_cost = sum(checks[c].cost for c in extra)
            if spent + add_cost > budget:
                continue
            trial = sel | extra
            gain = sum(g.value for g in items if g.hyp_id not in covered and all(c in trial for c in g.checks))
            ratio = gain / add_cost if add_cost > 0 else float("inf")
            key = (ratio, gain, -add_cost, h.hyp_id)
            if best_key is None or key > best_key:
                best, best_key = (extra, add_cost), key
        if best is None:
            break
        sel |= best[0]
        spent += best[1]
        covered = set(covered_by(sel, items, checks))
    return PlanResult(sorted(sel), sorted(covered), plan_value(sel, items, checks), plan_cost(sel, checks),
                      "HEURISTIC", time.perf_counter() - t0, "greedy", budget)
