import pandas as pd
import streamlit as st

from app_pages.common import header
from immunex.intelligence.hypotheses import Hypothesis
from immunex.optimization import exhaustive, gira, greedy, risk_ranking
from immunex.optimization.problem import Check

w = header("GIRA Planner", "Pick the set of checks that completes the most valuable investigations within the minutes you have.")
eng = w.eng

with st.expander("The textbook example from our proposal (computed live, not a picture)", expanded=False):
    b = st.slider("Budget (min)", 3, 20, 9, key="tb_budget")
    blocked = st.multiselect("Mark inaccessible", ["A12", "B08", "C04", "D02", "E05"], key="tb_block")
    chk = {v: Check(v, "COUNT", c, v not in blocked, risk=r) for v, c, r in
           [("A12", 4, 0.90), ("B08", 3, 0.55), ("C04", 5, 0.85), ("D02", 4, 0.40), ("E05", 3, 0.35)]}

    def mk(i, k, cs, v):
        h = Hypothesis(i, "EX", k, cs, {c: 0 for c in cs})
        h.value = v
        return h
    hy = [mk("H1", "UNCONFIRMED_TRANSFER", ["A12", "B08"], 0.80), mk("H2", "LOCAL_QUANTITY_MISMATCH", ["C04"], 0.65),
          mk("H3", "UNCONFIRMED_TRANSFER", ["B08", "D02"], 0.70), mk("H4", "DUPLICATE_POSTING", ["E05"], 0.45)]
    rr, gg, bf = risk_ranking.solve(chk, hy, b), gira.solve(chk, hy, b), exhaustive.solve(chk, hy, b)
    st.dataframe(pd.DataFrame([{"method": n, "checks": ", ".join(r.selected), "complete investigations": ", ".join(r.covered),
                                "value": round(r.objective, 2), "minutes": r.cost, "status": r.status}
                               for n, r in [("independent risk ranking", rr), ("GIRA (CP-SAT)", gg), ("brute force check", bf)]]),
                 hide_index=True, width="stretch")

st.subheader("Live plan for the current warehouse")
hyps = [h for h in eng.current_hypotheses if h.testable and h.status != "CONTRADICTED"]
if not hyps:
    st.info("Nothing to investigate right now. Inject something in the Simulation Lab or advance the clock.")
    st.stop()
budget = st.slider("Inspection budget for this session (minutes)", 4, 60, int(eng.cfg["audit"]["budget_minutes"] - eng.cfg["audit"]["exploration_minutes"]))
checks = eng.make_checks(hyps)
cand_bins = sorted({c.split(":")[2] for c in checks if c.startswith("COUNT:")})
block = st.multiselect("Bins that are blocked right now (forklift, spill, safety)", cand_bins,
                       default=sorted(b for b in cand_bins if b in eng.blocked_extra))
eng.blocked_extra = set(block) | {b for b in eng.blocked_extra if b not in cand_bins}
checks = eng.make_checks(hyps)
tl = eng.cfg["gira"]["time_limit_s"]
res = {"GIRA (CP-SAT)": gira.solve(checks, hyps, budget, time_limit=tl), "Greedy bundles": greedy.solve(checks, hyps, budget),
       "Independent risk ranking": risk_ranking.solve(checks, hyps, budget)}
cols = st.columns(3)
for col, (name, r) in zip(cols, res.items()):
    col.metric(name, f"value {r.objective:.3f}", f"{r.cost} of {budget} min · {len(r.covered)} complete")
    col.caption(f"solver: {r.status}, {r.runtime_s * 1000:.0f} ms")
st.caption("Value = sum of p·L over investigations whose checks are ALL in the plan. A half-finished bundle earns nothing. "
           "OPTIMAL means CP-SAT proved it, FEASIBLE would only mean best found within the time limit.")

g = res["GIRA (CP-SAT)"]
cov = set(g.covered)
rows = []
for c in g.selected:
    hs = [h for h in hyps if c in h.checks and h.hyp_id in cov]
    rows.append({"check": c, "minutes": checks[c].cost, "record score": round(checks[c].risk, 2),
                 "completes": ", ".join(f"{h.hyp_id} ({h.kind})" for h in hs), "value it unlocks": round(sum(h.value for h in hs), 3)})
st.subheader("Why these checks")
st.dataframe(pd.DataFrame(rows).sort_values("value it unlocks", ascending=False) if rows else pd.DataFrame(), hide_index=True, width="stretch")
rr_only = set(res["Independent risk ranking"].selected) - set(g.selected)
if rr_only:
    st.caption("Risk ranking would also count " + ", ".join(sorted(rr_only)) + " - high scores on their own, but they do not "
               "finish any investigation inside this budget.")
skipped = [h for h in hyps if h.hyp_id not in cov]
if skipped:
    with st.expander(f"{len(skipped)} investigations not scheduled, and why"):
        out = []
        for h in skipped:
            blocked_c = [c for c in h.checks if not checks[c].accessible]
            out.append({"hypothesis": h.hyp_id, "type": h.kind, "value": round(h.value, 3),
                        "reason": "needs a blocked location: " + ", ".join(blocked_c) if blocked_c else "does not fit the remaining budget / lower value per minute"})
        st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch")

if st.button("Start an inspection session with this budget", type="primary"):
    w.session = eng.session(budget, "gira")
    w.note(f"inspection session started ({budget} min)")
    st.switch_page("app_pages/inspections.py")
