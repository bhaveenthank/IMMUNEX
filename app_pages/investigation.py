import json

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app_pages.common import TYPE_COLORS, header, rec_label
from immunex import types as T

w = header("Investigation Centre", "Evidence around an incident and the competing explanations IMMUNEX built from it.")
eng = w.eng
incs = sorted(eng.incidents.open.values(), key=lambda i: (i.reason == "watchlist", -(i.risk * i.importance)))
if not incs:
    st.info("No open incidents. Try the Simulation Lab: inject a hidden transfer and a failed pick.")
    st.stop()

labels = {f"{i.incident_id} · {rec_label(i.anchor)} · {i.reason} · score {i.risk:.2f}": i for i in incs}
inc = labels[st.selectbox("Incident", list(labels))]
c = st.columns(5)
c[0].metric("Anchor", rec_label(inc.anchor))
c[1].metric("Opened because", inc.reason)
c[2].metric("Score", f"{inc.risk:.2f}")
c[3].metric("Open orders for this SKU", inc.orders)
c[4].metric("Status", inc.status)

st.subheader("Competing explanations")
hs = sorted(inc.hypotheses, key=lambda h: -h.q)
st.dataframe(pd.DataFrame([{"hypothesis": h.hyp_id, "type": h.kind, "planning weight q": round(h.q, 3), "value p·L": round(h.value, 3),
                            "supporting": ", ".join(sorted(h.support_types)), "contradicting": ", ".join(sorted(h.contradict_types)),
                            "checks needed": ", ".join(h.checks) or "-", "status": h.status, "why": h.explanation} for h in hs]),
             width="stretch", hide_index=True)
st.caption("q is a softmax planning weight, not a verified probability that this cause happened. UNKNOWN is always kept and never optimised.")

top = next((h for h in hs if h.testable), None)
if top:
    st.success(f"Suggested: check {' and '.join(c.split(':', 1)[1].replace(':', ' @ ') for c in top.checks)} first - {top.explanation}.")

ret = eng.graph.retrieve(inc.anchor, eng.now, eng.window, eng.cfg["risk"]["max_hops"])
st.subheader(f"Evidence graph ({len(ret.events)} events reached, {len(ret.records)} records)")
nodes = set(ret.nodes)
inc_node = f"INC:{inc.incident_id}"
if inc_node in eng.graph.G:
    nodes.add(inc_node)
for h in inc.hypotheses:
    if f"HYP:{h.hyp_id}" not in eng.graph.G:
        eng.graph.add_hypothesis(h, eng.now)
    nodes.add(f"HYP:{h.hyp_id}")
nodes = list(nodes)[:160]
G = eng.graph.G.subgraph(nodes)
pos = nx.spring_layout(nx.Graph(G), seed=3, k=0.6)
ex, ey = [], []
for a, b in G.edges():
    ex += [pos[a][0], pos[b][0], None]
    ey += [pos[a][1], pos[b][1], None]
fig = go.Figure([go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="#cbd5e1", width=1), hoverinfo="skip")])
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
    fig.add_trace(go.Scatter(x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers", name=typ,
                             marker=dict(size=14 if typ in ("record", "incident", "hypothesis") else 9, color=color), text=txt, hoverinfo="text"))
fig.update_layout(height=480, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(visible=False), yaxis=dict(visible=False), plot_bgcolor="white")
st.plotly_chart(fig, width="stretch")

st.subheader("Timeline (what the planner could see)")
tl = [{"time": T.fmt_time(e.event_time), "received": T.fmt_time(e.ingest_time), "event": e.event_id, "kind": e.kind,
       "where": e.bin or f"{e.src} -> {e.dst or '??'}", "qty": e.qty, "status": e.status, "ref": e.ref} for e in ret.events]
st.dataframe(pd.DataFrame(tl[::-1]), width="stretch", hide_index=True, height=300)
st.download_button("Download incident evidence (JSON)", json.dumps({"incident": inc.incident_id, "anchor": list(inc.anchor),
                   "hypotheses": [h.to_dict() for h in hs], "events": [e.to_dict() for e in ret.events]}, default=str, indent=2),
                   file_name=f"{inc.incident_id}_evidence.json")
