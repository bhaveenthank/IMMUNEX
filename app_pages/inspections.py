import pandas as pd
import streamlit as st

from app_pages.common import header
from immunex import types as T

w = header("Inspection Console", "One task at a time. After each count the plan is recomputed with the minutes that are left.")
eng = w.eng
s = w.session
if s is None:
    st.info("No session running. Start one from the GIRA Planner.")
    if st.button("Start a 40 minute session now"):
        w.session = eng.session(40, "gira")
        st.rerun()
    st.stop()

mode = "Physical (type the count)" if w.manual_only else st.radio("Count mode", ["Simulation (count service)", "Physical (type the count)"],
                                                                    horizontal=True, help="Physical mode is for a real demo shelf.")
c = st.columns(3)
c[0].metric("Minutes left", s.remaining, f"-{s.minutes_used} used")
c[1].metric("Checks done", len(s.done))
c[2].metric("Plans computed", len(s.plans))

key = (tuple(s.order), frozenset(eng.blocked_extra))
if getattr(s, "_ui_key", None) != key:       # only replan when something actually changed
    s._ui_plan = s.plan()
    s._ui_key = key
res, checks = s._ui_plan
nxt = s.next_check(res, checks)
if nxt is None or s.cost_of(nxt) > s.remaining:
    st.success("Nothing left that is worth the remaining minutes. Finish the session to get correction proposals.")
else:
    kind, target = T.parse_check_id(nxt)
    with st.container(border=True):
        st.markdown(f"#### Task {len(s.done) + 1}: {'Count' if kind == 'COUNT' else 'Review'} · est. {s.cost_of(nxt)} min")
        if kind == "COUNT":
            sku, b = target
            info = w.profile.bins[b]
            st.markdown(f"**Bin {b}** · zone {info.zone} · level {info.level}  \n**{sku}** · {w.profile.sku_names.get(sku, '')}")
            st.caption("Blind count: the WMS quantity is hidden until you submit.")
            st.markdown("1. scan the bin label `BIN-" + b + "`  2. scan the product `SKU-" + sku + "`  3. enter what you see")
            qty = None
            if mode.startswith("Physical"):
                qty = st.number_input("Observed quantity", min_value=0, step=1, value=0, key=f"q_{nxt}")
            b1, b2 = st.columns(2)
            if b1.button("Submit count", type="primary"):
                o = s.execute(nxt, observed=int(qty) if qty is not None else None, source="manual" if qty is not None else "simulation")
                w.note(f"counted {sku}@{b}: {o.observed} (WMS said {o.recorded})")
                st.toast(f"Counted {o.observed}. WMS had {o.recorded} ({o.diff:+d}).")
                st.rerun()
            if b2.button("Location not accessible"):
                s.report_inaccessible(b)
                w.note(f"{b} reported inaccessible")
                st.rerun()
        else:
            st.markdown(f"**Ledger review of receipt {target}** - check the paperwork: was it posted twice?")
            if st.button("Do the review", type="primary"):
                r = s.execute(nxt)
                w.note(f"review {target}: {'duplicate confirmed' if r else 'no duplicate'}")
                st.rerun()

st.subheader("Current plan")
st.dataframe(pd.DataFrame([{"check": c, "minutes": checks[c].cost, "done": c in s.done} for c in res.selected]),
             hide_index=True, width="stretch")
if s.done:
    st.subheader("Results so far")
    rows = []
    for c in s.order:
        r = s.done[c]
        rows.append({"check": c, "observed": getattr(r, "observed", r), "WMS": getattr(r, "recorded", "-"),
                     "difference": getattr(r, "diff", "-")})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
if s.events_log:
    st.subheader("Replanning log")
    for t, m in s.events_log:
        st.write(f"`{T.fmt_time(t)}` {m}")
st.subheader("Hypothesis status")
st.dataframe(pd.DataFrame([{"hypothesis": h.hyp_id, "type": h.kind, "status": h.status, "value": round(h.value, 3),
                            "evidence": ", ".join(sorted(h.support_types | h.contradict_types))}
                           for h in s.hyps if h.status != "UNVERIFIED"]), hide_index=True, width="stretch")

if st.button("Finish session and create correction proposals"):
    props = eng.reconcile(s.observations, links=s.links(), auto_approve=False)
    w.pending = props
    w.session = None
    w.note(f"session finished, {len(props)} proposal(s)")
    st.switch_page("app_pages/reconciliation.py")
