import pandas as pd
import streamlit as st

from app_pages import ui
from app_pages.common import page
from immunex import types as T

w = page("Inspection Console", "One task at a time. After each count the plan is recomputed with the minutes that are left.", "Operations")
eng = w.eng
s = w.session
if s is None:
    with ui.card("nosession"):
        ui.section("No session running", "Start one from the GIRA Planner, or kick off a standard 40 minute session here.", ico="scan")
        c1, c2 = st.columns([1, 3])
        if c1.button("Start a 40 min session", type="primary"):
            w.session = eng.session(40, "gira")
            st.rerun()
        with c2:
            st.page_link("app_pages/gira_planner.py", label="Plan it first in the GIRA Planner", icon=":material/route:")
    st.stop()

key = (tuple(s.order), frozenset(eng.blocked_extra))
if getattr(s, "_ui_key", None) != key:       # only replan when something actually changed
    s._ui_plan = s.plan()
    s._ui_key = key
res, checks = s._ui_plan
nxt = s.next_check(res, checks)
todo = [c for c in res.selected if c not in s.done]

used_pct = 100 * s.minutes_used / max(1, s.budget)
ui.stats([
    ui.stat("Minutes left", s.remaining, "clock", "coral", f"of {s.budget} in this session", progress=100 - used_pct, meta=("remaining", f"{100 - used_pct:.0f}%")),
    ui.stat("Checks done", len(s.done), "check", "green", f"{len(todo)} still planned"),
    ui.stat("Plans computed", len(s.plans), "route", "teal", "one after every count"),
    ui.stat("Hypotheses ruled out", sum(1 for h in s.hyps if h.status == "CONTRADICTED"), "x", "red",
            f"{sum(1 for h in s.hyps if h.status == 'CONFIRMED')} confirmed"),
])

left, right = st.columns([1.15, 1], gap="medium")
with left:
    mode = "Physical (type the count)" if w.manual_only else st.segmented_control(
        "Count mode", ["Simulation (count service)", "Physical (type the count)"], default="Simulation (count service)",
        help="Physical mode is for a real demo shelf.") or "Simulation (count service)"
    if nxt is None or s.cost_of(nxt) > s.remaining:
        with ui.card("done", "teal"):
            ui.section("All worthwhile checks are done", "Nothing left that's worth the remaining minutes. Finish to get correction proposals.", ico="check")
    else:
        kind, target = T.parse_check_id(nxt)
        if kind == "COUNT":
            sku, b = target
            info = w.profile.bins[b]
            ui.html(f'<div class="ix-task"><div class="k">Task {len(s.done) + 1} · count · est. {s.cost_of(nxt)} min</div>'
                    f'<div class="big">Bin {ui.esc(b)}</div><div class="sku">{ui.esc(sku)} · {ui.esc(w.profile.sku_names.get(sku, ""))}</div>'
                    f'<div style="color:#a9cfd4;font-size:.8rem;margin-top:2px">zone {ui.esc(info.zone)} · level {info.level} · blind count, the WMS number stays hidden</div>'
                    f'<div class="ix-steps"><div class="ix-step"><b>1 · Scan bin</b><span class="ix-mono">BIN-{ui.esc(b)}</span></div>'
                    f'<div class="ix-step"><b>2 · Scan product</b><span class="ix-mono">SKU-{ui.esc(sku)}</span></div>'
                    f'<div class="ix-step"><b>3 · Count</b>enter what is really there</div></div></div>')
            qty = None
            if mode.startswith("Physical"):
                qty = st.number_input("Observed quantity", min_value=0, step=1, value=0, key=f"q_{nxt}")
            b1, b2 = st.columns(2)
            if b1.button("Submit count", type="primary", width="stretch"):
                o = s.execute(nxt, observed=int(qty) if qty is not None else None, source="manual" if qty is not None else "simulation")
                w.note(f"counted {sku}@{b}: {o.observed} (WMS said {o.recorded})")
                st.toast(f"Counted {o.observed}. WMS had {o.recorded} ({o.diff:+d}).")
                st.rerun()
            if b2.button("Location not accessible", width="stretch"):
                s.report_inaccessible(b)
                w.note(f"{b} reported inaccessible")
                st.rerun()
        else:
            ui.html(f'<div class="ix-task"><div class="k">Task {len(s.done) + 1} · ledger review · est. {s.cost_of(nxt)} min</div>'
                    f'<div class="big">{ui.esc(target)}</div><div class="sku">Check the paperwork: was this receipt posted twice?</div></div>')
            if st.button("Do the review", type="primary", width="stretch"):
                r = s.execute(nxt)
                w.note(f"review {target}: {'duplicate confirmed' if r else 'no duplicate'}")
                st.rerun()

    with ui.card("plan"):
        ui.section("Current plan", "Recomputed with the remaining minutes after every result.", ico="route")
        steps = []
        for c in res.selected:
            done = c in s.done
            steps.append(f'<div class="ix-feed-i"><div class="ic" style="background:{"#e2f4ed" if done else "#fdebe4"}">'
                         f'{ui.icon("check" if done else "scan", 15, ui.GREEN if done else ui.CORAL)}</div>'
                         f'<div><div class="t">{ui.esc(c.split(":", 1)[1].replace(":", " @ "))}</div>'
                         f'<div class="m">{checks[c].cost} min · {"done" if done else ("next" if c == nxt else "planned")}</div></div></div>')
        ui.html('<div class="ix-feed">' + ("".join(steps) or '<div class="ix-stat-sub">empty plan</div>') + "</div>")

with right:
    with ui.card("results"):
        ui.section("Results so far", "Observed vs what the WMS said", ico="clipboard")
        if s.done:
            rows = []
            for c in s.order:
                r = s.done[c]
                rows.append({"check": c.split(":", 1)[1].replace(":", " @ "), "observed": getattr(r, "observed", "duplicate" if r else "no duplicate"),
                             "WMS": getattr(r, "recorded", "-"), "difference": getattr(r, "diff", "-")})
            st.dataframe(pd.DataFrame(rows).astype(str), hide_index=True, width="stretch")
        else:
            ui.html('<div class="ix-stat-sub">No checks yet. Submit the first task on the left.</div>')
    with ui.card("hyps"):
        ui.section("Hypothesis status", "Supported, confirmed or contradicted by the counts", ico="layers")
        hs = [h for h in s.hyps if h.status != "UNVERIFIED"]
        ui.html("".join(f'<div class="ix-feed-i"><div><div class="t"><b>{ui.esc(h.kind.replace("_", " ").title())}</b> {ui.status(h.status)}</div>'
                        f'<div class="m">value {h.value:.3f} · {ui.esc(", ".join(sorted(h.support_types | h.contradict_types))[:140])}</div></div></div>' for h in hs)
                or '<div class="ix-stat-sub">Nothing tested yet.</div>')
    if s.events_log:
        with ui.card("replan"):
            ui.section("Replanning log", ico="pulse")
            ui.html('<div class="ix-time">' + "".join(f'<div class="ix-time-i">{ui.esc(m)}<div class="w">{T.fmt_time(t)}</div></div>' for t, m in s.events_log) + "</div>")
    if st.button("Finish session and create correction proposals", type="primary", width="stretch"):
        props = eng.reconcile(s.observations, links=s.links(), auto_approve=False)
        w.pending = props
        w.session = None
        w.note(f"session finished, {len(props)} proposal(s)")
        st.switch_page("app_pages/reconciliation.py")
