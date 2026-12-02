"""results/runs.csv -> results/summary.csv, results/paired_comparisons.csv, results/key_numbers.json

    python scripts/analyse_results.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluation.statistics import paired, summary  # noqa: E402

R = ROOT / "results"


def main():
    runs = pd.read_csv(R / "runs.csv")
    s = summary(runs)
    s.to_csv(R / "summary.csv", index=False)
    p = paired(runs)
    p.to_csv(R / "paired_comparisons.csv", index=False)
    key = {}
    for (exp, ds, sc), g in runs.groupby(["experiment", "dataset_id", "scenario"]):
        k = f"{exp}|{ds}|{sc}"
        key[k] = {pol: {m: (None if pd.isna(v) else round(float(v), 4)) for m, v in gg[[
            "location_iri", "resolution_efficiency", "median_resolution_hours", "unnecessary_check_rate",
            "resolved_episodes", "unresolved_fraction", "plan_gain_vs_greedy_pct", "plan_gain_vs_risk_rank_pct",
            "plan_gira_beats_greedy_share", "solver_runtime_mean_s", "solver_runtime_max_s", "top3_hypothesis_recall",
            "incorrect_adjustments", "unauthorized_adjustments"]].mean().items()} for pol, gg in g.groupby("policy")}
        key[k]["_n_seeds"] = int(g.seed.nunique())
    (R / "key_numbers.json").write_text(json.dumps(key, indent=2))
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    main_rows = p[(p.metric.isin(["location_iri", "resolution_efficiency", "median_resolution_hours", "unnecessary_check_rate"]))
                  & (p.baseline.isin(["risk_rank", "greedy_bundle", "round_robin"]))]
    print(main_rows[["experiment", "dataset_id", "scenario", "metric", "baseline", "baseline_mean", "target_mean",
                     "relative_improvement_pct", "ci95_low", "ci95_high", "ci_excludes_zero"]].round(3).to_string(index=False))
    del np


if __name__ == "__main__":
    main()
