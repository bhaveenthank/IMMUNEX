"""Figures for the report, straight from results/*.csv (no numbers typed by hand).

    python scripts/generate_figures.py   -> report/figures/*.pdf + *.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "results"
OUT = ROOT / "report" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
ORDER = ["random", "round_robin", "abc", "risk_rank", "greedy_bundle", "gira"]
LABEL = {"random": "Random", "round_robin": "Round-robin", "abc": "ABC", "risk_rank": "Indep. risk",
         "greedy_bundle": "Greedy bundles", "gira": "GIRA"}
COL = {"random": "#9ca3af", "round_robin": "#6b7280", "abc": "#a16207", "risk_rank": "#2563eb", "greedy_bundle": "#7c3aed", "gira": "#0f766e"}
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / f"{name}.pdf")
    fig.savefig(OUT / f"{name}.png", dpi=200)
    plt.close(fig)


def ci(x):
    x = np.asarray(x, float)
    rng = np.random.default_rng(2026)
    m = rng.choice(x, (5000, len(x))).mean(1)
    return x.mean() - np.quantile(m, 0.025), np.quantile(m, 0.975) - x.mean()


def main():
    runs = pd.read_csv(R / "runs.csv")
    daily = pd.read_csv(R / "daily.csv")
    main_runs = runs[(runs.experiment == "main") & runs.scenario.isin(["normal", "stress"])]

    # 1) daily inaccuracy, normal vs stress
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.4), sharey=False)
    for ax, sc in zip(axes, ["normal", "stress"]):
        d = daily[(daily.experiment == "main") & (daily.scenario == sc)]
        for p in ORDER:
            m = d[d.policy == p].groupby("day").location_iri.mean()
            ax.plot(m.index, m.values, label=LABEL[p], color=COL[p], lw=1.6 if p == "gira" else 1.0)
        ax.set_title(f"Synthetic, {sc} ({d.seed.nunique()} seeds)")
        ax.set_xlabel("simulated day")
        ax.set_ylabel("location inaccuracy %")
    axes[0].legend(frameon=False, ncol=2, fontsize=7)
    save(fig, "fig_daily_iri")

    # 2) KPI bars with 95% CI
    kpis = [("resolution_efficiency", "resolved episodes / audit hour"), ("location_iri", "mean inaccuracy %")]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.4))
    for ax, (k, lab) in zip(axes, kpis):
        x = np.arange(len(ORDER))
        for j, sc in enumerate(["normal", "stress"]):
            vals = [main_runs[(main_runs.scenario == sc) & (main_runs.policy == p)][k] for p in ORDER]
            means = [v.mean() for v in vals]
            err = np.array([ci(v) for v in vals]).T
            ax.bar(x + (j - 0.5) * 0.38, means, 0.38, yerr=err, capsize=2, label=sc,
                   color=[COL[p] for p in ORDER], alpha=1.0 if j == 0 else 0.55, edgecolor="black", lw=0.3)
        ax.set_xticks(x, [LABEL[p] for p in ORDER], rotation=30, ha="right")
        ax.set_ylabel(lab)
    axes[0].legend(["normal (solid)", "stress (light)"], frameon=False, fontsize=7)
    save(fig, "fig_kpi_bars")

    # 3) solver runtime vs size
    if (R / "scalability.csv").exists():
        s = pd.read_csv(R / "scalability.csv")
        g = s.groupby("n_checks").agg(gira=("gira_runtime_s", "mean"), gmax=("gira_runtime_s", "max"),
                                      greedy=("greedy_runtime_s", "mean"))
        fig, ax = plt.subplots(figsize=(3.4, 2.4))
        ax.plot(g.index, g.gira, "o-", color=COL["gira"], label="GIRA CP-SAT (mean)")
        ax.plot(g.index, g.gmax, ":", color=COL["gira"], label="GIRA (max)")
        ax.plot(g.index, g.greedy, "s--", color=COL["greedy_bundle"], label="greedy")
        ax.axhline(5, color="#dc2626", lw=0.8, ls="--")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("candidate checks")
        ax.set_ylabel("seconds")
        ax.legend(frameon=False, fontsize=7)
        save(fig, "fig_solver_runtime")

    # 4) ablations
    ab = runs[runs.experiment == "ablation"]
    if not ab.empty:
        pols = ["gira", "gira_no_safe", "gira_no_graph", "gira_no_feedback", "gira_no_replan"]
        fig, ax = plt.subplots(figsize=(3.4, 2.4))
        x = np.arange(len(pols))
        for j, sc in enumerate(["normal", "stress"]):
            vals = [ab[(ab.scenario == sc) & (ab.policy == p)].resolution_efficiency for p in pols]
            ax.bar(x + (j - 0.5) * 0.38, [v.mean() for v in vals], 0.38, yerr=np.array([ci(v) for v in vals]).T, capsize=2,
                   label=sc, color=COL["gira"], alpha=1.0 if j == 0 else 0.5)
        ax.set_xticks(x, ["full", "no safe", "no graph", "no feedback", "no replan"], rotation=30, ha="right")
        ax.set_ylabel("resolved / audit hour")
        ax.legend(frameon=False, fontsize=7)
        save(fig, "fig_ablation")
    print("figures written to", OUT)


if __name__ == "__main__":
    main()
