"""results/*.csv -> report/generated/{tables.tex, numbers.tex}

Every number in the report comes through here, so nothing is typed by hand.
    python scripts/report_tables.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "results"
OUT = ROOT / "report" / "generated"
OUT.mkdir(parents=True, exist_ok=True)
NAME = {"random": "Random", "round_robin": "Round-robin", "abc": "ABC", "risk_rank": "Indep.\\ risk", "greedy_bundle": "Greedy bundles", "gira": "GIRA"}
ORDER = ["round_robin", "abc", "risk_rank", "greedy_bundle", "gira"]
KPI = [("location_iri", "Inaccuracy \\% $\\downarrow$", 2), ("resolution_efficiency", "Resolved / audit-h $\\uparrow$", 2),
       ("median_resolution_hours", "Median h to resolve $\\downarrow$", 1), ("unnecessary_check_rate", "Unnecessary checks \\% $\\downarrow$", 1),
       ("unresolved_fraction", "Unresolved at day 30 $\\downarrow$", 2)]


def macro(name, val, nd=1):
    return f"\\providecommand{{\\{name}}}{{{val:.{nd}f}}}\n" if isinstance(val, float) else f"\\providecommand{{\\{name}}}{{{val}}}\n"


def main():
    runs = pd.read_csv(R / "runs.csv")
    pp = pd.read_csv(R / "paired_comparisons.csv")
    man = json.loads((R / "run_manifest.json").read_text())
    groups = {"table_main.tex": [("main", "immunex_synthetic_v1", "normal", "Synthetic, normal (2\\% faults)"),
                                 ("main", "immunex_synthetic_v1", "stress", "Synthetic, combined stress")],
              "table_footwear.tex": [("footwear", "footwear_warehouse_v1+synthetic_ops", "normal", "Footwear semi-synthetic, normal"),
                                     ("footwear", "footwear_warehouse_v1+synthetic_ops", "stress", "Footwear semi-synthetic, stress")]}
    head = "\\begin{tabular}{l" + "r" * len(ORDER) + "}\\toprule\nKPI & " + " & ".join(NAME[p] for p in ORDER) + "\\\\\\midrule\n"
    for fname, items in groups.items():
        blocks = []
        for exp, ds, sc, cap in items:
            s = runs[(runs.experiment == exp) & (runs.dataset_id == ds) & (runs.scenario == sc)]
            g = s.groupby("policy")
            rows = [f"\\multicolumn{{6}}{{l}}{{\\textit{{{cap}, {s.seed.nunique()} seeds}}}}\\\\"]
            for k, lab, nd in KPI:
                cells = [f"{g[k].mean()[p]:.{nd}f}{{\\scriptsize$\\pm${g[k].std()[p]:.{nd}f}}}" for p in ORDER]
                rows.append(lab + " & " + " & ".join(cells) + "\\\\")
            blocks.append("\n".join(rows))
        (OUT / fname).write_text(head + "\n\\midrule\n".join(blocks) + "\n\\bottomrule\\end{tabular}\n")

    nums = [macro("nRuns", int(man["runs"])), macro("gitCommit", man["git_commit"]), macro("nSeeds", len(man["seeds"]))]

    def pv(exp, sc, metric, base, field):
        r = pp[(pp.experiment == exp) & (pp.scenario == sc) & (pp.metric == metric) & (pp.baseline == base)]
        return float(r[field].iloc[0])
    for tag, exp, sc in [("N", "main", "normal"), ("S", "main", "stress"), ("FN", "footwear", "normal"), ("FS", "footwear", "stress"), ("NL", "nature_lens", "nature_lens")]:
        for base, bt in [("risk_rank", "Risk"), ("greedy_bundle", "Greedy"), ("round_robin", "RR")]:
            for metric, mt in [("resolution_efficiency", "Eff"), ("location_iri", "Iri"), ("median_resolution_hours", "Time"), ("unnecessary_check_rate", "Unn")]:
                try:
                    nums.append(macro(f"rel{tag}{mt}{bt}", pv(exp, sc, metric, base, "relative_improvement_pct")))
                    nums.append(macro(f"base{tag}{mt}{bt}", pv(exp, sc, metric, base, "baseline_mean"), 2))
                    nums.append(macro(f"gira{tag}{mt}", pv(exp, sc, metric, base, "target_mean"), 2))
                    nums.append(macro(f"sig{tag}{mt}{bt}", "yes" if pv(exp, sc, metric, base, "ci_excludes_zero") else "no"))
                except (IndexError, KeyError):
                    pass
    ab = runs[runs.experiment.isin(["ablation", "nature_lens"])].groupby(["experiment", "scenario", "policy"]).resolution_efficiency.mean()
    for sc, t in [("normal", "N"), ("stress", "S")]:
        for p, pt in [("gira", "Full"), ("gira_no_safe", "NoSafe"), ("gira_no_graph", "NoGraph"), ("gira_no_feedback", "NoFeedback"), ("gira_no_replan", "NoReplan")]:
            nums.append(macro(f"ab{t}{pt}", float(ab[("ablation", sc, p)]), 2))
    for p, pt in [("gira", "Full"), ("gira_no_safe", "NoSafe"), ("risk_rank", "Risk")]:
        nums.append(macro(f"nl{pt}", float(ab[("nature_lens", "nature_lens", p)]), 2))
    g = runs[(runs.policy == "gira") & (runs.experiment == "main")].groupby("scenario")
    for sc, t in [("normal", "N"), ("stress", "S")]:
        nums.append(macro(f"planBeat{t}", 100 * float(g.plan_gira_beats_greedy_share.mean()[sc]), 0))
        nums.append(macro(f"planGainGreedy{t}", float(g.plan_gain_vs_greedy_pct.mean()[sc]), 2))
        nums.append(macro(f"planGainRisk{t}", float(g.plan_gain_vs_risk_rank_pct.mean()[sc]), 1))
        nums.append(macro(f"recall{t}", 100 * float(g.top3_hypothesis_recall.mean()[sc]), 0))
    gg = runs[runs.policy.str.startswith("gira")]
    nums.append(macro("solverMeanMs", 1000 * float(gg.solver_runtime_mean_s.mean()), 1))
    nums.append(macro("solverMaxS", float(gg.solver_runtime_max_s.max()), 2))
    nums.append(macro("solverOptPct", 100 * float(gg.solver_optimal_share.mean()), 1))
    nums.append(macro("incorrectAdj", int(runs.incorrect_adjustments.sum())))
    nums.append(macro("unauthAdj", int(runs.unauthorized_adjustments.sum())))
    nums.append(macro("attemptedTx", float(runs[runs.experiment == "main"].attempted_transactions.mean()), 0))
    sca = pd.read_csv(R / "scalability.csv").groupby("n_checks")
    nums.append(macro("scaTwoK", float(sca.gira_runtime_s.mean()[2000]), 1))
    nums.append(macro("scaGainMin", float(sca.gain_vs_greedy_pct.mean().min()), 1))
    nums.append(macro("scaGainMax", float(sca.gain_vs_greedy_pct.mean().max()), 1))
    (OUT / "numbers.tex").write_text("% generated by scripts/report_tables.py - do not edit\n" + "".join(nums))
    print("wrote tables + numbers to", OUT)


if __name__ == "__main__":
    main()
