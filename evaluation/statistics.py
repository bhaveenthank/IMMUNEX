"""Seed-level summaries and paired comparisons with bootstrap confidence intervals.

Unit of analysis = one simulation run (one seed). We never treat transactions inside a run as
independent samples. With 10 seeds the intervals are honest but wide.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

KPIS = ["location_iri", "resolution_efficiency", "median_resolution_hours", "unnecessary_check_rate",
        "resolved_episodes", "unresolved_fraction", "discrepancies_found", "final_iri"]
LOWER_BETTER = {"location_iri", "median_resolution_hours", "unnecessary_check_rate", "unresolved_fraction", "final_iri"}
KEYS = ["experiment", "dataset_id", "scenario"]


def bootstrap_ci(x, n=10000, seed=2026, alpha=0.05):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def summary(runs: pd.DataFrame) -> pd.DataFrame:
    g = runs.groupby(KEYS + ["policy"])
    out = g[KPIS].agg(["mean", "std"])
    out.columns = [f"{a}_{b}" for a, b in out.columns]
    out["n_seeds"] = g.size()
    return out.reset_index()


def paired(runs: pd.DataFrame, target="gira") -> pd.DataFrame:
    rows = []
    for key, grp in runs.groupby(KEYS):
        piv = {k: grp.pivot_table(index="seed", columns="policy", values=k) for k in KPIS}
        pols = [p for p in grp.policy.unique() if p != target]
        if target not in grp.policy.unique():
            continue
        for b in pols:
            for k in KPIS:
                t = piv[k]
                if b not in t or target not in t:
                    continue
                both = t[[target, b]].dropna()
                d = both[target] - both[b]
                lo, hi = bootstrap_ci(d)
                bm, tm = both[b].mean(), both[target].mean()
                rel = np.nan if bm == 0 or np.isnan(bm) else (100 * (bm - tm) / bm if k in LOWER_BETTER else 100 * (tm - bm) / bm)
                rows.append(dict(zip(KEYS, key), metric=k, target=target, baseline=b, n_pairs=len(d), baseline_mean=bm,
                                 target_mean=tm, mean_diff=d.mean(), ci95_low=lo, ci95_high=hi, relative_improvement_pct=rel,
                                 target_better=bool((d.mean() < 0) if k in LOWER_BETTER else (d.mean() > 0)),
                                 ci_excludes_zero=bool(lo > 0 or hi < 0)))
    return pd.DataFrame(rows)
