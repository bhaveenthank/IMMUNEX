import pandas as pd
import streamlit as st

from app_pages import ui
from app_pages.common import page, rec_label
from immunex import types as T

w = page("Control Centre", "Inventory health, open incidents and what IMMUNEX wants checked next.", "Overview")
eng = w.eng

alerts = [i for i in eng.incidents.open.values() if i.reason != "watchlist"]
watch = [i for i in eng.incidents.open.values() if i.reason == "watchlist"]
risks = eng.risk_cache
thr = eng.cfg["risk"]["open_threshold"]
high = sum(1 for r in risks.values() if r >= thr)
moderate = sum(1 for r in risks.values() if 0.2 <= r < thr)
affected = sum(1 for i in alerts if i.orders > 0)
pending = [p for p in eng.proposals if p.status == "PENDING"]
held = [p for p in eng.proposals if p.status == "HELD"]
day_start = w.day * T.MIN_PER_DAY
today_events = sum(1 for e in eng.store.all if e.ingest_time >= day_start)
shorts_today = sum(1 for e in eng.store.short_picks if e.ingest_time >= day_start)
hour = int((w.now % T.MIN_PER_DAY) // 60)
shift = "Morning shift" if hour < 12 else ("Afternoon shift" if hour < 17 else "Evening shift")
audit_h = eng.cfg["audit"]["hour"]

ui.hero(f"{shift} · day {w.day + 1}", f"{len(alerts)} record{'s' if len(alerts) != 1 else ''} need a look today",
        "Danger signals weighed against safe evidence, investigated through the event graph, checked with the fewest minutes.",
        [("alert", "Open alerts", len(alerts), "failed pick or score ≥ 0.6"),
         ("eye", "Watchlist", len(watch), "score 0.2 – 0.6, no alert"),
         ("check", "Corrections applied", eng.recon.applied, "all verified + approved"),
         ("clipboard", "Waiting for approval", len(pending), f"{len(held)} on sync hold")],
        chips=[f'{ui.icon("clock", 14, "#ffd3c2")} next audit {audit_h:02d}:00',
               f'{ui.icon("cpu", 14, "#ffd3c2")} model <span class="ix-mono">{ui.esc(eng.model.version)}</span>'])

n = max(1, len(eng.universe))
ui.stats([
    ui.stat("Tracked SKU-bin records", f"{len(eng.universe):,}", "layers", "teal", "incl. empty destinations",
            progress=100 * sum(1 for r in eng.universe if eng.wms.get(r) > 0) / n, meta=("holding stock in WMS", f"{100 * sum(1 for r in eng.universe if eng.wms.get(r) > 0) / n:.0f}%")),
    ui.stat("High-score records", high, "target", "coral", f"{moderate} more on the watchlist", delta=f"≥ {thr}",
            progress=100 * high / n, meta=("share of records", f"{100 * high / n:.1f}%")),
    ui.stat("Alerts touching open orders", affected, "cart", "amber", "orders waiting on these SKUs",
            progress=100 * affected / max(1, len(alerts)), meta=("of open alerts", f"{affected}/{len(alerts)}")),
    ui.stat("Events received today", f"{today_events:,}", "pulse", "violet", f"{shorts_today} short pick(s) today",
            delta="live", delta_tone="green", progress=min(100, today_events / 4), meta=("feed volume", "")),
])

left, right = st.columns([1.75, 1], gap="medium")
with left:
    with ui.card("map"):
        br = w.bin_risk()
        zones = {}
        for b, info in w.profile.bins.items():
            zones.setdefault(info.zone, []).append(info)
        hot_total = sum(1 for v in br.values() if v >= 0.2)
        ui.section("Warehouse risk map", "Every square is a bin, coloured by the highest score among its records.",
                   ui.badge(f"{hot_total} bins on watch", "coral"), "pin")
        blocks = []
        for z in sorted(zones):
            bins = sorted(zones[z], key=lambda b: (b.aisle, b.column, b.level, b.bin_id))
            hot = sum(1 for b in bins if br.get(b.bin_id, 0) >= 0.2)
            tiles = "".join(
                f'<div class="ix-tile" data-tip="{ui.esc(b.bin_id)} · L{b.level} · max score {br.get(b.bin_id, 0):.2f}'
                f'{"" if b.accessible else " · forklift only"}"><span class="ix-tile-box" style="background:{ui.risk_colour(br.get(b.bin_id, 0), b.accessible)}"></span></div>'
                for b in bins)
            blocks.append(f'<div class="ix-zone"><div class="ix-zone-h">Zone {ui.esc(z)}<span>{len(bins)} bins · {hot} hot</span></div>'
                          f'<div class="ix-tiles">{tiles}</div></div>')
        ui.html('<div class="ix-grid c2">' + "".join(blocks) + "</div>" + ui.legend_risk())

with right:
    with ui.card("feed"):
        ui.section("Live activity", "What just happened in the warehouse and in IMMUNEX", '<span class="ix-live">Live</span>', "pulse")
        items = []
        for e in list(eng.store.short_picks)[-3:][::-1]:
            items.append(("cart", "red", f"Short pick <b>{ui.esc(e.sku)}</b> at {ui.esc(e.bin)}: got {e.qty} of {e.requested}", T.fmt_time(e.event_time)))
        for p in [p for p in eng.proposals if p.status == "APPLIED"][-2:][::-1]:
            items.append(("check", "green", f"Correction <b>{ui.esc(p.proposal_id)}</b> applied ({ui.esc(p.kind.replace('_', ' ').lower())})", T.fmt_time(p.created_at)))
        for i in sorted(alerts, key=lambda i: -i.opened_at)[:3]:
            items.append(("alert", "coral", f"Incident <b>{ui.esc(i.incident_id)}</b> opened on {ui.esc(rec_label(i.anchor))}", T.fmt_time(i.opened_at)))
        for t, m in w.log[-3:][::-1]:
            items.append(("zap", "teal", ui.esc(m), T.fmt_time(t)))
        ui.feed(items[:8])

c1, c2 = st.columns([1.75, 1], gap="medium")
with c1:
    with ui.card("queue"):
        ui.section("Priority queue", "Sorted by score × order importance. Watchlist entries get hypotheses but no alert.", ico="target")
        rows = []
        for i in sorted(eng.incidents.open.values(), key=lambda i: -(i.risk * i.importance)):
            best = max((h for h in i.hypotheses if h.testable), key=lambda h: h.q, default=None)
            rows.append({"Incident": i.incident_id, "Record": rec_label(i.anchor), "Type": "alert" if i.reason != "watchlist" else "watch",
                         "Score": float(i.risk), "Open orders": i.orders, "Lead explanation": best.kind.replace("_", " ").lower() if best else "-",
                         "Status": i.status.replace("_", " ").lower()})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=330,
                     column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0.0, max_value=1.0, format="%.2f")})
with c2:
    with ui.card("quick"):
        ui.section("Quick actions", "Jump straight into the usual jobs", ico="zap")
        a, b = st.columns(2)
        with a:
            with st.container(key="qa-coral"):
                st.page_link("app_pages/simulation_lab.py", label="Inject a fault", icon=":material/science:")
            with st.container(key="qa-amber"):
                st.page_link("app_pages/gira_planner.py", label="Plan checks", icon=":material/route:")
        with b:
            with st.container(key="qa-teal"):
                st.page_link("app_pages/investigation.py", label="Investigate", icon=":material/hub:")
            with st.container(key="qa-violet"):
                st.page_link("app_pages/evaluation.py", label="See results", icon=":material/query_stats:")

ui.section("Pending actions", "Things waiting on a person", ico="clipboard")
sess = w.session
pend = [("coral", "Proposals to approve", len(pending), "Verified counts turned into corrections, need a supervisor.", "app_pages/reconciliation.py", "Review now"),
        ("teal", "Open alerts", len(alerts), "Failed picks and high scores waiting for an investigation.", "app_pages/investigation.py", "Investigate"),
        ("red", "Inspection session", (len([c for c in sess.plans[-1].selected if c not in sess.done]) if sess and sess.plans else 0),
         "Checks still planned in the running session." if sess else "No session running right now.", "app_pages/inspections.py", "Open console")]
cols = st.columns(3, gap="medium")
for col, (tone, title, n_, desc, target, label) in zip(cols, pend):
    fg, bg = ui.TONES[tone]
    with col:
        with ui.card(f"pend-{tone}"):
            ui.html(f'<div class="ix-pend" style="border:0;padding:0"><div class="ix-pend-h"><span class="ix-ico" style="background:{bg};color:{fg}">'
                    f'{ui.icon({"coral": "clipboard", "teal": "alert", "red": "scan"}[tone], 19, fg)}</span>'
                    f'<span class="n" style="background:{fg}">{n_}</span></div><div class="tt">{ui.esc(title)}</div><div class="dd">{ui.esc(desc)}</div></div>')
            with st.container(key=f"go-{tone}"):
                st.page_link(target, label=label, icon=":material/arrow_forward:")

st.caption("Scores are model scores, not measured accuracy. Physical stock of uncounted records is unknown in live use, so this page never shows an accuracy number from scores.")
