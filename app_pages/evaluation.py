import json

import pandas as pd
import plotly.express as px
import streamlit as st

from app_pages import ui
from app_pages.common import ROOT, page

w = page("Evaluation & Reports", "Measured results from the benchmark scripts. Simulation results, not real warehouse savings.", "Research")
R = ROOT / "results"
if not (R / "runs.csv").exists():
    st.warning("No results yet. Run `python scripts/run_benchmark.py` then `python scripts/analyse_results.py`.")
    st.stop()
runs = pd.read_csv(R / "runs.csv")
daily = pd.read_csv(R / "daily.csv")
paired = pd.read_csv(R / "paired_comparisons.csv") if (R / "paired_comparisons.csv").exists() else pd.DataFrame()
man = json.loads((R / "run_manifest.json").read_text()) if (R / "run_manifest.json").exists() else {}
LABEL = {"random": "Random", "round_robin": "Round-robin", "abc": "ABC", "risk_rank": "Indep. risk", "greedy_bundle": "Greedy bundles",
         "gira": "GIRA", "gira_no_safe": "GIRA no safe", "gira_no_graph": "GIRA no graph", "gira_no_feedback": "GIRA no feedback",
         "gira_no_replan": "GIRA no replan"}
NAMES = {"location_iri": ("Inventory inaccuracy", "%", True), "resolution_efficiency": ("Resolved per audit hour", "", False),
         "median_resolution_hours": ("Median hours to resolve", "h", True), "unnecessary_check_rate": ("Unnecessary checks", "%", True),
         "unresolved_fraction": ("Unresolved at day 30", "", True)}

ui.hero("Benchmark · held-out seeds", f"{man.get('runs', len(runs))} simulation runs, same workload for every method",
        "Each policy replays the same 30-day schedule with the same 45 minutes a day. Only what it counts differs.",
        [("flask", "Runs", man.get("runs", len(runs)), f"{len(man.get('seeds', []))} seeds per cell"),
         ("bars", "Methods compared", runs.policy.nunique(), "6 main + 4 ablations"),
         ("cpu", "Solver mean", f"{1000 * runs[runs.policy == 'gira'].solver_runtime_mean_s.mean():.1f} ms", "CP-SAT per plan"),
         ("shield", "Wrong corrections", int(runs.incorrect_adjustments.sum()), "across every run")])

with ui.card("filters", "teal"):
    c1, c2, c3 = st.columns([1, 1.3, 1.4])
    exps = sorted(runs.experiment.unique())
    exp = c1.selectbox("Experiment", exps, index=exps.index("main") if "main" in exps else 0)
    sub = runs[runs.experiment == exp]
    scs = sorted(sub.scenario.unique())
    with c2:
        sc = st.segmented_control("Scenario", scs, default="normal" if "normal" in scs else scs[0]) or scs[0]
    dss = sorted(sub.dataset_id.unique())
    with c3:
        ds = st.segmented_control("Dataset", dss, default=dss[0], format_func=lambda d: "footwear (semi-synthetic)" if "footwear" in d else "synthetic") or dss[0]
s = sub[(sub.scenario == sc) & (sub.dataset_id == ds)]
agg = s.groupby("policy")[list(NAMES)].agg(["mean", "std"])

cards = []
for k, (lab, unit, low) in NAMES.items():
    if "gira" not in agg.index:
        break
    g = agg.loc["gira", (k, "mean")]
    others = {p: agg.loc[p, (k, "mean")] for p in agg.index if p != "gira"}
    best_p = min(others, key=others.get) if low else max(others, key=others.get)
    bv = others[best_p]
    better = g < bv if low else g > bv
    cards.append(ui.stat(lab, f"{g:.2f}{unit}", "target" if low else "trend", "coral" if better else "slate",
                         f"best baseline: {LABEL.get(best_p, best_p)} {bv:.2f}{unit}", delta="GIRA ahead" if better else "baseline ahead",
                         delta_tone="green" if better else "amber"))
if cards:
    ui.stats(cards, cols=5)

a, b = st.columns([1.15, 1], gap="medium")
with a:
    with ui.card("kpi"):
        ui.section(f"KPIs by method · mean ± sd over {s.seed.nunique()} seeds", ico="bars")
        order = [p for p in ["random", "round_robin", "abc", "risk_rank", "greedy_bundle", "gira", "gira_no_safe", "gira_no_graph",
                             "gira_no_feedback", "gira_no_replan"] if p in agg.index]
        tbl = pd.DataFrame({NAMES[k][0]: [f"{agg.loc[p, (k, 'mean')]:.2f} ± {agg.loc[p, (k, 'std')]:.2f}" for p in order] for k in NAMES},
                           index=[LABEL.get(p, p) for p in order])
        st.dataframe(tbl, width="stretch")
        metric = st.segmented_control("Chart", list(NAMES), default="resolution_efficiency", format_func=lambda k: NAMES[k][0]) or "resolution_efficiency"
        m = s.groupby("policy")[metric].agg(["mean", "std"]).reindex(order).reset_index()
        m["label"] = m.policy.map(LABEL)
        fig = px.bar(m, x="label", y="mean", error_y="std", color="policy", color_discrete_map={**ui.POLICY_COLORS, **{p: "#f3b39c" for p in order if p.startswith("gira_")}})
        ui.style_fig(fig, 280, legend=False)
        fig.update_layout(xaxis_title=None, yaxis_title=NAMES[metric][0])
        st.plotly_chart(fig, width="stretch")
with b:
    with ui.card("daily"):
        ui.section("Daily location-level inaccuracy", "End of each simulated day, mean over seeds", ico="trend")
        d = daily[(daily.experiment == exp) & (daily.scenario == sc) & (daily.run_id.str.startswith("footwear" if "footwear" in ds else "synthetic"))]
        if not d.empty:
            mm = d.groupby(["policy", "day"]).location_iri.mean().reset_index()
            mm["method"] = mm.policy.map(LABEL)
            fig = px.line(mm, x="day", y="location_iri", color="policy", color_discrete_map=ui.POLICY_COLORS, labels={"location_iri": "inaccuracy %"})
            fig.for_each_trace(lambda t: t.update(name=LABEL.get(t.name, t.name), line=dict(width=3 if t.name == "gira" else 1.6)))
            ui.style_fig(fig, 300)
            st.plotly_chart(fig, width="stretch")
    if "plan_gain_vs_greedy_pct" in s and s.policy.eq("gira").any():
        g = s[s.policy == "gira"]
        with ui.card("plan"):
            ui.section("Same planning instance, three planners", "Logged during the runs", ico="route")
            ui.stats([ui.stat("vs greedy", f"{g.plan_gain_vs_greedy_pct.mean():+.2f}%", "route", "violet", "investigation value"),
                      ui.stat("GIRA strictly better", f"{100 * g.plan_gira_beats_greedy_share.mean():.0f}%", "check", "teal", "of instances"),
                      ui.stat("vs risk ranking", f"{g.plan_gain_vs_risk_rank_pct.mean():+.1f}%", "trend", "coral", "investigation value")], cols=3)

if not paired.empty:
    pp = paired[(paired.experiment == exp) & (paired.scenario == sc) & (paired.dataset_id == ds) & paired.metric.isin(list(NAMES))]
    if not pp.empty:
        with ui.card("paired"):
            ui.section("GIRA vs each baseline", "Paired by seed, 95% bootstrap CI of the difference. 'excludes zero' = the difference is clear.", ico="search")
            show = pp[["metric", "baseline", "baseline_mean", "target_mean", "relative_improvement_pct", "ci95_low", "ci95_high", "ci_excludes_zero"]].copy()
            show["metric"] = show.metric.map(lambda k: NAMES[k][0])
            show["baseline"] = show.baseline.map(lambda p: LABEL.get(p, p))
            st.dataframe(show.round(3), hide_index=True, width="stretch", height=300,
                         column_config={"relative_improvement_pct": st.column_config.NumberColumn("GIRA better by %", format="%.1f"),
                                        "ci_excludes_zero": st.column_config.CheckboxColumn("excludes zero")})

c1, c2 = st.columns([1.2, 1], gap="medium")
with c1:
    if (R / "scalability.csv").exists():
        with ui.card("scale"):
            ui.section("Solver runtime vs problem size", "Random synthetic instances, 5 per size, 5 s limit", ico="cpu")
            sca = pd.read_csv(R / "scalability.csv")
            sc_agg = (sca.groupby("n_checks", as_index=False)
                      .agg(mean_s=("gira_runtime_s", "mean"), std_s=("gira_runtime_s", "std"),
                           status=("gira_status", lambda x: "OPTIMAL" if (x == "OPTIMAL").all() else "FEASIBLE (5 s cap)")))
            sc_agg["size"] = sc_agg["n_checks"].astype(str)
            sc_agg["label"] = sc_agg["mean_s"].map(lambda v: f"{v:.3f}s" if v < 0.1 else f"{v:.2f}s")
            fig = px.bar(sc_agg, x="size", y="mean_s", error_y="std_s", text="label", color="status",
                         color_discrete_map={"OPTIMAL": ui.CORAL, "FEASIBLE (5 s cap)": ui.AMBER},
                         labels={"mean_s": "CP-SAT seconds", "size": "candidate checks", "status": ""})
            fig.update_traces(textposition="outside", cliponaxis=False)
            ui.style_fig(fig, 290, legend=True)
            fig.update_layout(margin=dict(l=8, r=8, t=22, b=16, autoexpand=True),
                              legend=dict(orientation="h", y=-0.22, yanchor="top", x=0, title_text=""))
            fig.update_xaxes(type="category")
            fig.update_yaxes(range=[0, sc_agg["mean_s"].max() * 1.18])
            st.plotly_chart(fig, width="stretch")
with c2:
    with ui.card("dl"):
        ui.section("Downloads", "Raw outputs, exactly what the report uses", ico="file")
        for f in ["runs.csv", "daily.csv", "paired_comparisons.csv", "summary.csv"]:
            if (R / f).exists():
                st.download_button(f, (R / f).read_bytes(), file_name=f, width="stretch", icon=":material/download:")

with ui.card("live"):
    h1, h2 = st.columns([3.2, 1], vertical_alignment="center")
    with h1:
        ui.section("Rerun a small experiment live", "Synthetic normal, seed 100, 10 days, risk ranking vs GIRA. Deterministic, a few seconds.", ico="flask")
    with h2:
        run_live = st.button("Run it", type="primary", width="stretch")
    if run_live:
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
                out.append({"method": LABEL[pol], **{NAMES[k][0]: round(r[k], 3) for k in NAMES}, "resolved": r["resolved_episodes"]})
        st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch")
