"""Brute force over all subsets. Only for small cases: used as the test oracle and in the demo."""
from __future__ import annotations

import itertools
import time

from immunex.optimization.problem import PlanResult, bundle_items, covered_by, plan_cost, plan_value


def solve(checks: dict, hyps: list, budget: int, max_free: int = 16) -> PlanResult:
    t0 = time.perf_counter()
    items = bundle_items(hyps, checks)
    done = {c for c, ch in checks.items() if ch.done}
    free = sorted({c for h in items for c in h.checks if checks[c].accessible and not checks[c].done})
    if len(free) > max_free:
        raise ValueError(f"too many free checks for brute force ({len(free)})")
    best = (-1.0, 0, ())
    for k in range(len(free) + 1):
        for comb in itertools.combinations(free, k):
            cost = sum(checks[c].cost for c in comb)
            if cost > budget:
                continue
            val = plan_value(set(comb) | done, items, checks)
            if val > best[0] + 1e-12 or (abs(val - best[0]) <= 1e-12 and cost < best[1]):
                best = (val, cost, comb)
    sel = set(best[2]) | done
    return PlanResult(sorted(sel), covered_by(sel, items, checks), plan_value(sel, items, checks), plan_cost(sel, checks),
                      "EXHAUSTIVE", time.perf_counter() - t0, "exhaustive", budget)
