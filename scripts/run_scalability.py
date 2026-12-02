"""How fast is CP-SAT on bigger planning problems? Random hypergraph instances, growing size.

    python scripts/run_scalability.py   -> results/scalability.csv

Instances are synthetic (labelled as such): 1.5 hypotheses per check, 1-4 checks per hypothesis,
budget = 10% of total check minutes. 5 instances per size, 5 s time limit like in the planner.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from immunex.intelligence.hypotheses import Hypothesis  # noqa: E402
from immunex.optimization import gira, greedy, risk_ranking  # noqa: E402
from immunex.optimization.problem import Check  # noqa: E402

SIZES = [20, 50, 100, 200, 500, 1000, 2000, 4000]


def instance(n, rng):
    checks = {f"V{i}": Check(f"V{i}", "COUNT", int(rng.integers(3, 6)), accessible=bool(rng.random() > 0.05), risk=float(rng.random()))
              for i in range(n)}
    ids = list(checks)
    hyps = []
    for j in range(int(1.5 * n)):
        k = int(rng.integers(1, 5))
        # local overlap: bundles draw from a small neighbourhood, like nearby bins
        c0 = int(rng.integers(0, n))
        pool = [ids[(c0 + d) % n] for d in range(8)]
        cs = list(rng.choice(pool, size=k, replace=False))
        h = Hypothesis(f"H{j}", f"I{j // 3}", "UNCONFIRMED_TRANSFER", cs, {c: 0 for c in cs})
        h.value = float(rng.uniform(0.05, 1.0))
        hyps.append(h)
    budget = int(0.1 * sum(c.cost for c in checks.values()))
    return checks, hyps, budget


def main():
    rows = []
    for n in SIZES:
        for rep in range(5):
            rng = np.random.default_rng([n, rep])
            checks, hyps, budget = instance(n, rng)
            g = gira.solve(checks, hyps, budget, time_limit=5.0)
            gr = greedy.solve(checks, hyps, budget)
            rr = risk_ranking.solve(checks, hyps, budget)
            rows.append({"n_checks": n, "n_hypotheses": len(hyps), "budget": budget, "rep": rep, "gira_status": g.status,
                         "gira_runtime_s": g.runtime_s, "gira_objective": g.objective, "greedy_objective": gr.objective,
                         "greedy_runtime_s": gr.runtime_s, "risk_rank_objective": rr.objective,
                         "gain_vs_greedy_pct": 100 * (g.objective - gr.objective) / gr.objective if gr.objective else np.nan})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(ROOT / "results" / "scalability.csv", index=False)


if __name__ == "__main__":
    main()
