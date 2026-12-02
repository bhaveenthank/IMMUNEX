"""GIRA - Graph-based Immune Response Allocation, solved with OR-Tools CP-SAT.

    max  sum_h value_h * y_h
    s.t. sum_v c_v x_v <= T                (budget, already-done checks cost 0)
         x_v <= a_v                        (accessibility)
         y_h <= x_v      for v in Q_h      (a hypothesis only counts when every check is in)
         y_h >= sum_{v in Q_h} x_v - |Q_h| + 1
         x, y binary

CP-SAT needs integers, so values are multiplied by `scale` (default 1000) and rounded. Ties are
broken in a second solve: keep the best value, minimise minutes. Both CP-SAT stages share the time
limit (the greedy warm start runs before and is not counted in it, it takes milliseconds on the
instances the simulator produces and ~8 s at 4000 candidate checks).
CP-SAT is warm started with the greedy plan, and if it ever hands back something worse than
greedy (only possible on big instances that hit the time limit) we keep the greedy plan and
report the status as FEASIBLE_GREEDY_KEPT. If CP-SAT returns nothing usable we fall back to
greedy and say so.
"""
from __future__ import annotations

import time

from ortools.sat.python import cp_model

from immunex.optimization import greedy
from immunex.optimization.problem import PlanResult, bundle_items, covered_by, plan_cost, plan_value

STATUS = {cp_model.OPTIMAL: "OPTIMAL", cp_model.FEASIBLE: "FEASIBLE", cp_model.INFEASIBLE: "INFEASIBLE",
          cp_model.MODEL_INVALID: "MODEL_INVALID", cp_model.UNKNOWN: "UNKNOWN"}


def solve(checks: dict, hyps: list, budget: int, time_limit: float = 5.0, scale: int = 1000, tie_break: bool = True) -> PlanResult:
    t0 = time.perf_counter()
    items = bundle_items(hyps, checks)
    if not items:
        done = {c for c, ch in checks.items() if ch.done}
        return PlanResult(sorted(done), [], 0.0, 0, "EMPTY", time.perf_counter() - t0, "gira", budget, scale)
    vids = sorted({c for h in items for c in h.checks} | {c for c, ch in checks.items() if ch.done})
    m = cp_model.CpModel()
    x = {v: m.NewBoolVar(f"x_{i}") for i, v in enumerate(vids)}
    for v in vids:
        ch = checks[v]
        if not ch.accessible:
            m.Add(x[v] == 0)
        elif ch.done:
            m.Add(x[v] == 1)
    cost_expr = sum(int(checks[v].cost) * x[v] for v in vids if not checks[v].done)
    m.Add(cost_expr <= int(budget))
    y, w = {}, {}
    for j, h in enumerate(items):
        yh = m.NewBoolVar(f"y_{j}")
        q = [x[v] for v in h.checks]
        for xv in q:
            m.AddImplication(yh, xv)
        m.Add(yh >= sum(q) - len(q) + 1)
        y[h.hyp_id] = yh
        w[h.hyp_id] = max(1, int(round(h.value * scale)))
    obj = sum(w[k] * y[k] for k in y)
    m.Maximize(obj)
    warm = greedy.solve(checks, hyps, budget)
    warm_sel = set(warm.selected)
    warm_cov = set(warm.covered)
    for v in vids:
        m.AddHint(x[v], 1 if v in warm_sel else 0)
    for k, yh in y.items():
        m.AddHint(yh, 1 if k in warm_cov else 0)
    # small instances (all the ones the simulator produces) stay single threaded and deterministic
    workers = 1 if len(vids) <= 300 else 8

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = max(0.05, time_limit * (0.8 if tie_break else 1.0))
    st = solver.Solve(m)
    status = STATUS.get(st, str(st))
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        res = greedy.solve(checks, hyps, budget)
        res.method = "gira"
        res.status = f"FALLBACK_GREEDY({status})"
        res.runtime_s = time.perf_counter() - t0
        return res
    sel = {v for v in vids if solver.Value(x[v])}
    best = int(round(solver.ObjectiveValue()))
    if tie_break:
        left = time_limit - (time.perf_counter() - t0)
        if left > 0.02:
            m.Add(obj >= best)
            m.Minimize(cost_expr)
            m.ClearHints()
            for v in vids:
                m.AddHint(x[v], 1 if v in sel else 0)
            s2 = cp_model.CpSolver()
            s2.parameters.num_workers = workers
            s2.parameters.random_seed = 0
            s2.parameters.max_time_in_seconds = left
            st2 = s2.Solve(m)
            if st2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                sel = {v for v in vids if s2.Value(x[v])}
    # only keep checks that actually belong to a covered bundle (or were already done)
    cov = covered_by(sel, items, checks)
    need = {c for h in items if h.hyp_id in cov for c in h.checks} | {v for v in vids if checks[v].done}
    sel = sel & need
    if plan_value(sel, items, checks) + 1e-9 < warm.objective:
        return PlanResult(warm.selected, warm.covered, warm.objective, warm.cost, "FEASIBLE_GREEDY_KEPT",
                          time.perf_counter() - t0, "gira", budget, scale)
    return PlanResult(sorted(sel), cov, plan_value(sel, items, checks), plan_cost(sel, checks), status,
                      time.perf_counter() - t0, "gira", budget, scale)
