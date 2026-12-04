import json

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from app_pages import ui
from app_pages.common import TYPE_COLORS, page, rec_label
from immunex import types as T

w = page("Investigation Centre", "Evidence around an incident and the competing explanations IMMUNEX built from it.", "Intelligence")
eng = w.eng
incs = sorted(eng.incidents.open.values(), key=lambda i: (i.reason == "watchlist", -(i.risk * i.importance)))
if not incs:
    with ui.card("empty"):
        ui.section("No open incidents", "Try the Simulation Lab: inject a hidden transfer, move the clock on, then send an order from that bin.", ico="check")
        st.page_link("app_pages/simulation_lab.py", label="Open the Simulation Lab", icon=":material/science:")
    st.stop()

with ui.card("select"):
    labels = {f"{i.incident_id} · {rec_label(i.anchor)} · {'alert' if i.reason != 'watchlist' else 'watch'} · score {i.risk:.2f}": i for i in incs}
    inc = labels[st.selectbox("Incident", list(labels))]

hs = sorted(inc.hypotheses, key=lambda h: -h.q)
reason = {"failed_pick": "failed pick", "risk_threshold": "score over 0.6", "watchlist": "watchlist"}.get(inc.reason, inc.reason)
ui.stats([
    ui.stat("Anchor record", rec_label(inc.anchor), "pin", "teal", w.profile.sku_names.get(inc.anchor[0], "")),
    ui.stat("Opened because", reason, "alert", "coral", f"at {T.fmt_time(inc.opened_at)}"),
    ui.stat("Score", f"{inc.risk:.2f}", "target", "amber", "max over involved records" if inc.r_plan else "",
            progress=100 * inc.risk, meta=("", "")),
    ui.stat("Open orders for this SKU", inc.orders, "cart", "violet", f"importance L = {inc.importance}"),
], cols=4)

left, right = st.columns([1, 1.25], gap="medium")
with left:
    with ui.card("hyp"):
        ui.section("Competing explanations", "q is a planning weight (softmax of evidence), not a proven probability.", ui.status(inc.status), "layers")
        out = []
        for k, h in enumerate(hs):
            top = k == 0 and h.testable
            checks = "".join(f'<span class="ix-tag chk">{ui.esc(c.split(":", 1)[1].replace(":", " @ "))}</span>' for c in h.checks)
            sup = "".join(f'<span class="ix-tag ok">{ui.esc(x.replace("_", " "))}</span>' for x in sorted(h.support_types))
            con = "".join(f'<span class="ix-tag no">{ui.esc(x.replace("_", " "))}</span>' for x in sorted(h.contradict_types))
            col = ui.CORAL if top else (ui.TEAL if h.testable else ui.SLATE)
            out.append(f'<div class="ix-hyp{" top" if top else ""}"><div class="ix-hyp-h"><b>{ui.esc(h.kind.replace("_", " ").title())}</b>'
                       f'<span class="ix-mono" style="font-size:.8rem;color:{col}">q {h.q:.2f}</span></div>'
                       f'<div class="ix-bar" style="margin-top:6px"><span style="width:{100 * h.q:.0f}%;background:{col}"></span></div>'
                       f'<div class="why">{ui.esc(h.explanation)}</div><div class="ix-tags">{sup}{con}</div>'
                       f'<div class="ix-tags" style="margin-top:6px">{checks or "<span class=ix-tag>no test bundle - kept visible, never optimised</span>"}</div></div>')
        ui.html("".join(out))
        top = next((h for h in hs if h.testable), None)
        if top:
            st.success("Check " + " and ".join(c.split(":", 1)[1].replace(":", " @ ") for c in top.checks) + f" first. {top.explanation}.")

ret = eng.graph.retrieve(inc.anchor, eng.now, eng.window, eng.cfg["risk"]["max_hops"])
with right:
    with ui.card("graph"):
        ui.section("Evidence graph", f"{len(ret.events)} events and {len(ret.records)} records reached (4 hops, 7 days, same SKU)", ico="graph")
        nodes = set(ret.nodes)
        inc_node = f"INC:{inc.incident_id}"
        if inc_node in eng.graph.G:
            nodes.add(inc_node)
        for h in inc.hypotheses:
            if f"HYP:{h.hyp_id}" not in eng.graph.G:
                eng.graph.add_hypothesis(h, eng.now)
            nodes.add(f"HYP:{h.hyp_id}")
        G = eng.graph.G.subgraph(list(nodes)[:160])
        pos = nx.spring_layout(nx.Graph(G), seed=3, k=0.6)
        ex, ey = [], []
        for a_, b_ in G.edges():
            ex += [pos[a_][0], pos[b_][0], None]
            ey += [pos[a_][1], pos[b_][1], None]
        fig = go.Figure([go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="#d6e1e3", width=1), hoverinfo="skip", showlegend=False)])
        for typ, color in TYPE_COLORS.items():
            ns = [n for n in G.nodes if G.nodes[n].get("type") == typ]
            if not ns:
                continue
            txt = []
            for n in ns:
                d = G.nodes[n]
                if typ == "event":
                    e = d["event"]
                    txt.append(f"{e.event_id}<br>{e.kind} {e.status or ''}<br>{T.fmt_time(e.event_time)}<br>qty {e.qty}")
                else:
                    txt.append(n)
            big = typ in ("record", "incident", "hypothesis")
            fig.add_trace(go.Scatter(x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers", name=typ,
                                     marker=dict(size=16 if big else 9, color=color, line=dict(width=2 if big else 0, color="white")),
                                     text=txt, hoverinfo="text"))
        ui.style_fig(fig, 470)
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        st.plotly_chart(fig, width="stretch")

with ui.card("timeline"):
    ui.section("Timeline", "Only what the planner could see at the time (received before now).", ico="clock")
    items = []
    for e in ret.events[::-1][:40]:
        where = e.bin or f"{e.src} → {e.dst or '??'}"
        st_ = f" {ui.status(e.status)}" if e.status in ("SHORT", "OK") else ""
        items.append(f'<div class="ix-time-i"><b>{ui.esc(e.kind.replace("_", " ").lower())}</b> · {ui.esc(where)} · qty {e.qty}{st_}'
                     f'<div class="w"><span class="ix-mono">{ui.esc(e.event_id)}</span> · happened {T.fmt_time(e.event_time)} · received {T.fmt_time(e.ingest_time)}'
                     f'{" · ref " + ui.esc(e.ref) if e.ref else ""}</div></div>')
    ui.html('<div class="ix-time">' + ("".join(items) or "no events in the window") + "</div>")
    st.download_button("Download incident evidence (JSON)", json.dumps({"incident": inc.incident_id, "anchor": list(inc.anchor),
                       "hypotheses": [h.to_dict() for h in hs], "events": [e.to_dict() for e in ret.events]}, default=str, indent=2),
                       file_name=f"{inc.incident_id}_evidence.json")
