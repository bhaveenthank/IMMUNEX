"""Greedy whole-bundle planner (our strongest baseline, also used to warm start CP-SAT).

Repeat: for every not-yet-covered hypothesis, look at the extra minutes its missing checks would
cost and the total value of ALL hypotheses that would become fully covered after adding them
(so shared checks are counted once and overlap is rewarded). Take the best value per minute
that still fits. Stop when nothing fits.

Only hypotheses that share a check with the candidate's missing checks can become newly covered,
so we only look at those (keeps it fast on big instances).
"""
from __future__ import annotations

import time
from collections import defaultdict

from immunex.optimization.problem import PlanResult, bundle_items, covered_by, plan_cost, plan_value


def solve(checks: dict, hyps: list, budget: int) -> PlanResult:
    t0 = time.perf_counter()
    items = [h for h in bundle_items(hyps, checks) if all(checks[c].accessible for c in h.checks)]
    by_check = defaultdict(list)
    for h in items:
        for c in h.checks:
            by_check[c].append(h)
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
            touched = {g.hyp_id: g for c in extra for g in by_check[c]} if extra else {h.hyp_id: h}
            gain = sum(g.value for g in touched.values() if g.hyp_id not in covered and all(c in trial for c in g.checks))
            ratio = gain / add_cost if add_cost > 0 else float("inf")
            key = (ratio, gain, -add_cost, h.hyp_id)
            if best_key is None or key > best_key:
                best, best_key = (extra, add_cost), key
        if best is None:
            break
        sel |= best[0]
        spent += best[1]
        for c in best[0]:
            for g in by_check[c]:
                if g.hyp_id not in covered and all(x in sel for x in g.checks):
                    covered.add(g.hyp_id)
    return PlanResult(sorted(sel), sorted(covered), plan_value(sel, items, checks), plan_cost(sel, checks),
                      "HEURISTIC", time.perf_counter() - t0, "greedy", budget)
