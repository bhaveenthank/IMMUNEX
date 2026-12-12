import pandas as pd
import streamlit as st

from app_pages import ui
from app_pages.common import page
from immunex.intelligence.hypotheses import Hypothesis
from immunex.optimization import exhaustive, gira, greedy, risk_ranking
from immunex.optimization.problem import Check

w = page("GIRA Planner", "Pick the set of checks that completes the most valuable investigations within the minutes you have.", "Intelligence")
eng = w.eng


def cmp_card(name, r, budget, win=False, sub=""):
    return (f'<div class="ix-cmp{" win" if win else ""}"><div class="nm"><span>{ui.esc(name)}</span>{ui.badge("best value", "coral") if win else ""}</div>'
            f'<div class="vv">{r.objective:.3f}</div><div class="mm">investigation value · {r.cost} of {budget} min · {len(r.covered)} complete</div>'
            f'<div class="ix-bar"><span style="width:{100 * r.cost / max(1, budget):.0f}%;background:{ui.CORAL if win else ui.TEAL}"></span></div>'
            f'<div class="ix-bar-meta"><span>{ui.esc(r.status.lower())}</span><span>{r.runtime_s * 1000:.0f} ms</span></div>'
            f'<div class="ix-stat-sub" style="margin-top:6px">{ui.esc(sub)}</div></div>')


hyps = [h for h in eng.current_hypotheses if h.testable and h.status != "CONTRADICTED"]
if not hyps:
    with ui.card("empty"):
        ui.section("Nothing to investigate right now", "Inject something in the Simulation Lab or move the clock on.", ico="check")
else:
    with ui.card("controls", "teal"):
        ui.section("Session settings", "The budget is the counting time for this session. Blocked bins are never planned.", ico="clock")
        c1, c2 = st.columns([1, 1.4], gap="large")
        default_b = int(eng.cfg["audit"]["budget_minutes"] - eng.cfg["audit"]["exploration_minutes"])
        budget = int(c1.number_input("Inspection budget (minutes)", min_value=4, max_value=1440, value=default_b, step=1, key=f"gira_budget_{id(eng)}"))
        checks = eng.make_checks(hyps)
        cand_bins = sorted({c.split(":")[2] for c in checks if c.startswith("COUNT:")})
        state_key = f"gira_blocked_{id(eng)}"
        if state_key not in st.session_state:
            st.session_state[state_key] = sorted(b for b in cand_bins if b in eng.blocked_extra)
        else:
            st.session_state[state_key] = [b for b in st.session_state[state_key] if b in cand_bins]
        block = c2.multiselect("Blocked right now (forklift, spill, safety)", cand_bins, key=state_key)
        eng.blocked_extra = set(block) | {b for b in eng.blocked_extra if b not in cand_bins}

    checks = eng.make_checks(hyps)
    tl = eng.cfg["gira"]["time_limit_s"]
    res = {"GIRA · CP-SAT": gira.solve(checks, hyps, budget, time_limit=tl), "Greedy bundles": greedy.solve(checks, hyps, budget),
           "Independent risk ranking": risk_ranking.solve(checks, hyps, budget)}
    best = max(v.objective for v in res.values())
    subs = {"GIRA · CP-SAT": "joint choice, a shared count is paid once", "Greedy bundles": "whole bundles, best value per minute first",
            "Independent risk ranking": "riskiest single records until time runs out"}
    ui.html('<div class="ix-grid c3">' + "".join(cmp_card(n, r, budget, win=(n.startswith("GIRA") and r.objective >= best - 1e-9), sub=subs[n])
                                                 for n, r in res.items()) + "</div>")
    st.caption("Value = sum of p·L over investigations whose checks are ALL in the plan, a half-checked one earns nothing. "
               "OPTIMAL means CP-SAT proved it, FEASIBLE would mean best found inside the time limit.")

    g = res["GIRA · CP-SAT"]
    cov = set(g.covered)
    a, b = st.columns([1.4, 1], gap="medium")
    with a:
        with ui.card("why"):
            ui.section("Why these checks", "Each selected check and the investigations it helps complete.", ico="route")
            rows = []
            for c in g.selected:
                hs = [h for h in hyps if c in h.checks and h.hyp_id in cov]
                rows.append({"check": c.split(":", 1)[1].replace(":", " @ "), "kind": checks[c].kind.lower(), "minutes": checks[c].cost,
                             "record score": round(checks[c].risk, 2), "completes": ", ".join(f"{h.kind.replace('_', ' ').lower()}" for h in hs),
                             "value unlocked": round(sum(h.value for h in hs), 3)})
            if rows:
                st.dataframe(pd.DataFrame(rows).sort_values("value unlocked", ascending=False), hide_index=True, width="stretch",
                             column_config={"record score": st.column_config.ProgressColumn("record score", min_value=0.0, max_value=1.0, format="%.2f")})
            else:
                st.info("No complete investigation fits in this budget. Try more minutes.")
            rr_only = set(res["Independent risk ranking"].selected) - set(g.selected)
            if rr_only:
                st.caption("Risk ranking would also count " + ", ".join(sorted(c.split(":", 1)[1].replace(":", " @ ") for c in rr_only)) +
                           ". High scores on their own, but they don't finish any investigation inside this budget.")
    with b:
        with ui.card("skipped"):
            skipped = [h for h in hyps if h.hyp_id not in cov]
            ui.section("Not scheduled", f"{len(skipped)} investigations left out, and why", ico="x")
            out = []
            for h in sorted(skipped, key=lambda h: -h.value)[:12]:
                blocked_c = [c for c in h.checks if not checks[c].accessible]
                why = ("needs a blocked location: " + ", ".join(c.split(":", 1)[1].replace(":", " @ ") for c in blocked_c)) if blocked_c \
                    else "lower value per minute / doesn't fit what's left"
                out.append(f'<div class="ix-feed-i"><div class="ic" style="background:{"#fbe7e4" if blocked_c else "#edf1f2"}">'
                           f'{ui.icon("lock" if blocked_c else "clock", 15, ui.RED if blocked_c else ui.SLATE)}</div>'
                           f'<div><div class="t"><b>{ui.esc(h.kind.replace("_", " ").title())}</b> · value {h.value:.3f}</div><div class="m">{ui.esc(why)}</div></div></div>')
            ui.html('<div class="ix-feed">' + ("".join(out) or '<div class="ix-stat-sub">Everything fits.</div>') + "</div>")
        if st.button("Start an inspection session with this budget", type="primary", width="stretch"):
            w.session = eng.session(budget, "gira")
            w.note(f"inspection session started ({budget} min)")
            st.switch_page("app_pages/inspections.py")

with st.expander("The textbook example from our proposal (computed live, not a picture)"):
    c1, c2 = st.columns([1, 1.6])
    b_ = c1.slider("Budget (min)", 3, 20, 9, key="tb_budget")
    blocked = c2.multiselect("Mark inaccessible", ["A12", "B08", "C04", "D02", "E05"], key="tb_block")
    chk = {v: Check(v, "COUNT", c, v not in blocked, risk=r) for v, c, r in
           [("A12", 4, 0.90), ("B08", 3, 0.55), ("C04", 5, 0.85), ("D02", 4, 0.40), ("E05", 3, 0.35)]}

    def mk(i, k, cs, v):
        h = Hypothesis(i, "EX", k, cs, {c: 0 for c in cs})
        h.value = v
        return h
    hy = [mk("H1", "UNCONFIRMED_TRANSFER", ["A12", "B08"], 0.80), mk("H2", "LOCAL_QUANTITY_MISMATCH", ["C04"], 0.65),
          mk("H3", "UNCONFIRMED_TRANSFER", ["B08", "D02"], 0.70), mk("H4", "DUPLICATE_POSTING", ["E05"], 0.45)]
    rr, gg, bf = risk_ranking.solve(chk, hy, b_), gira.solve(chk, hy, b_), exhaustive.solve(chk, hy, b_)
    ui.html('<div class="ix-grid c3">' + cmp_card("Independent risk ranking", rr, b_, sub="checks: " + ", ".join(rr.selected)) +
            cmp_card("GIRA · CP-SAT", gg, b_, win=True, sub="checks: " + ", ".join(gg.selected)) +
            cmp_card("Brute force (oracle)", bf, b_, sub="every subset tried, same answer as GIRA") + "</div>")
