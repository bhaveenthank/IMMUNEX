"""Independent risk ranking: count the riskiest records one by one until the minutes run out."""
from __future__ import annotations

import time

from immunex.optimization.problem import PlanResult, covered_by, plan_cost, plan_value


def solve(checks: dict, hyps: list, budget: int) -> PlanResult:
    t0 = time.perf_counter()
    order = sorted((c for c in checks.values() if c.kind == "COUNT" and c.accessible and not c.done),
                   key=lambda c: (-c.risk, c.cost, c.check_id))
    sel = {c for c, ch in checks.items() if ch.done}
    spent = 0
    for c in order:
        if spent + c.cost <= budget:
            sel.add(c.check_id)
            spent += c.cost
    items = [h for h in hyps if h.testable and all(c in checks for c in h.checks)]
    return PlanResult(sorted(sel), covered_by(sel, items, checks), plan_value(sel, items, checks), plan_cost(sel, checks),
                      "HEURISTIC", time.perf_counter() - t0, "risk_ranking", budget)
