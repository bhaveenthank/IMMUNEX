import json

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages.common import ROOT, header

w = header("Evaluation & Reports", "Measured results from the benchmark scripts. Simulation results, not real warehouse savings.")
R = ROOT / "results"
if not (R / "runs.csv").exists():
    st.warning("No results yet. Run `python scripts/run_benchmark.py` then `python scripts/analyse_results.py`.")
    st.stop()
runs = pd.read_csv(R / "runs.csv")
daily = pd.read_csv(R / "daily.csv")
paired = pd.read_csv(R / "paired_comparisons.csv") if (R / "paired_comparisons.csv").exists() else pd.DataFrame()
man = json.loads((R / "run_manifest.json").read_text()) if (R / "run_manifest.json").exists() else {}
st.caption(f"{man.get('runs', len(runs))} runs · held-out seeds {man.get('seeds', '')} · code {man.get('git_commit', '?')} · finished {man.get('finished', '?')}")

NAMES = {"location_iri": "Inventory inaccuracy % (lower better)", "resolution_efficiency": "Resolved episodes per audit hour",
         "median_resolution_hours": "Median hours to resolution", "unnecessary_check_rate": "Unnecessary checks %",
         "unresolved_fraction": "Unresolved share at day 30"}
exp = st.selectbox("Experiment", sorted(runs.experiment.unique()), index=sorted(runs.experiment.unique()).index("main") if "main" in runs.experiment.unique() else 0)
sub = runs[runs.experiment == exp]
sc = st.radio("Scenario", sorted(sub.scenario.unique()), horizontal=True, index=sorted(sub.scenario.unique()).index("normal") if "normal" in sub.scenario.unique() else 0)
ds = st.radio("Dataset", sorted(sub.dataset_id.unique()), horizontal=True)
s = sub[(sub.scenario == sc) & (sub.dataset_id == ds)]

agg = s.groupby("policy")[list(NAMES)].agg(["mean", "std"])
tbl = pd.DataFrame({NAMES[k]: [f"{agg.loc[p, (k, 'mean')]:.2f} ± {agg.loc[p, (k, 'std')]:.2f}" for p in agg.index] for k in NAMES}, index=agg.index)
st.subheader(f"KPIs - mean ± sd over {s.seed.nunique()} seeds")
st.dataframe(tbl, width="stretch")

if not paired.empty:
    pp = paired[(paired.experiment == exp) & (paired.scenario == sc) & (paired.dataset_id == ds) & paired.metric.isin(list(NAMES))]
    if not pp.empty:
        st.subheader("GIRA vs each baseline (paired by seed, 95% bootstrap CI of the difference)")
        st.dataframe(pp[["metric", "baseline", "baseline_mean", "target_mean", "relative_improvement_pct", "ci95_low", "ci95_high", "ci_excludes_zero"]]
                     .round(3), hide_index=True, width="stretch")

d = daily[(daily.experiment == exp) & (daily.scenario == sc) & (daily.run_id.str.startswith("footwear" if "footwear" in ds else "synthetic"))]
if not d.empty:
    m = d.groupby(["policy", "day"]).location_iri.mean().reset_index()
    fig = px.line(m, x="day", y="location_iri", color="policy", labels={"location_iri": "inaccuracy % (end of day)"}, height=360)
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
    st.subheader("Daily location-level inaccuracy")
    st.plotly_chart(fig, width="stretch")

if "plan_gain_vs_greedy_pct" in s and s.policy.eq("gira").any():
    g = s[s.policy == "gira"]
    st.subheader("Same planning instance, three planners")
    c = st.columns(3)
    c[0].metric("GIRA value vs greedy", f"{g.plan_gain_vs_greedy_pct.mean():+.2f}%")
    c[1].metric("Instances where GIRA beat greedy", f"{100 * g.plan_gira_beats_greedy_share.mean():.0f}%")
    c[2].metric("GIRA value vs risk ranking", f"{g.plan_gain_vs_risk_rank_pct.mean():+.1f}%")

if (R / "scalability.csv").exists():
    st.subheader("Solver runtime vs problem size (synthetic instances)")
    sca = pd.read_csv(R / "scalability.csv")
    fig = px.box(sca, x="n_checks", y="gira_runtime_s", points="all", height=320, labels={"gira_runtime_s": "CP-SAT seconds", "n_checks": "candidate checks"})
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white")
    st.plotly_chart(fig, width="stretch")

st.subheader("Downloads")
c = st.columns(4)
for col, f in zip(c, ["runs.csv", "daily.csv", "paired_comparisons.csv", "summary.csv"]):
    if (R / f).exists():
        col.download_button(f, (R / f).read_bytes(), file_name=f, width="stretch")

st.subheader("Rerun a small experiment live")
st.caption("Synthetic normal scenario, seed 100, 10 days, risk ranking vs GIRA. Deterministic, takes a few seconds.")
if st.button("Run it"):
    from evaluation.benchmark import run_policy, scenario_config
    from immunex.simulator.event_generator import build_schedule
    from immunex.simulator.layout import load_profile
    cfg = scenario_config("synthetic", "normal")
    cfg["simulation"]["days"] = 10
    prof = load_profile(cfg, 100)
    sch = build_schedule(prof, cfg, 100)
    out = []
    with st.spinner("running..."):
        for pol in ["risk_rank", "gira"]:
            r, _, _ = run_policy(prof, sch, cfg, pol, 100)
            out.append({"policy": pol, **{NAMES[k]: round(r[k], 3) for k in NAMES}, "resolved": r["resolved_episodes"]})
    st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch")
