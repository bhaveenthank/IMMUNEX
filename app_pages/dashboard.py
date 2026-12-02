import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app_pages.common import header, rec_label

w = header("Control Centre", "Inventory health, open incidents and what IMMUNEX wants checked next.")
eng = w.eng

alerts = [i for i in eng.incidents.open.values() if i.reason != "watchlist"]
watch = [i for i in eng.incidents.open.values() if i.reason == "watchlist"]
risks = eng.risk_cache
high = sum(1 for r in risks.values() if r >= eng.cfg["risk"]["open_threshold"])
affected = sum(1 for i in alerts if i.orders > 0)
pending = [p for p in eng.proposals if p.status in ("PENDING", "HELD")]

c = st.columns(6)
c[0].metric("Tracked SKU-bin records", len(eng.universe))
c[1].metric("Open incidents (alerts)", len(alerts), help="failed pick, or model score >= 0.6")
c[2].metric("Watchlist", len(watch), help="score between 0.2 and 0.6, gets hypotheses but no alert")
c[3].metric("Incidents with open orders", affected)
c[4].metric("Corrections applied", eng.recon.applied)
c[5].metric("Proposals waiting", len(pending))
st.caption("Scores are model scores, not measured accuracy. In live use the physical stock of uncounted records is unknown, "
           "so this page never claims an accuracy number from scores.")

left, right = st.columns([3, 2])
with left:
    st.subheader("Warehouse risk map")
    br = w.bin_risk()
    xs, ys, col, txt, sym = [], [], [], [], []
    for b, info in w.profile.bins.items():
        xs.append(info.x)
        ys.append(info.y + (info.level - 1) * 1.2)
        col.append(br.get(b, 0.0))
        sym.append("circle" if info.accessible else "x")
        txt.append(f"{b}<br>zone {info.zone}, level {info.level}<br>max score {br.get(b, 0):.2f}" + ("" if info.accessible else "<br>not accessible"))
    fig = go.Figure(go.Scatter(x=xs, y=ys, mode="markers", text=txt, hoverinfo="text",
                               marker=dict(size=13, color=col, colorscale=[[0, "#e6f4f1"], [0.3, "#fde68a"], [0.6, "#f97316"], [1, "#b91c1c"]],
                                           cmin=0, cmax=1, symbol=sym, line=dict(width=0.5, color="#475569"),
                                           colorbar=dict(title="max score"))))
    fig.update_layout(height=430, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(visible=False), yaxis=dict(visible=False),
                      plot_bgcolor="white")
    st.plotly_chart(fig, width="stretch")
    st.caption("Each dot is a bin, colour = highest score among its records. x = not accessible for manual counts.")

with right:
    st.subheader("Priority queue")
    rows = []
    for i in sorted(eng.incidents.open.values(), key=lambda i: -(i.risk * i.importance)):
        best = max((h for h in i.hypotheses if h.testable), key=lambda h: h.q, default=None)
        rows.append({"incident": i.incident_id, "record": rec_label(i.anchor), "type": "alert" if i.reason != "watchlist" else "watch",
                     "reason": i.reason, "score": round(i.risk, 2), "open orders": i.orders,
                     "lead explanation": best.kind if best else "-", "status": i.status})
    st.dataframe(pd.DataFrame(rows), width="stretch", height=430, hide_index=True)

st.subheader("Recent activity")
act = [{"time": t, "what": m} for t, m in w.log[-8:]][::-1]
for inc in sorted(eng.incidents.all.values(), key=lambda i: -(i.closed_at or 0))[:5]:
    if inc.closed_at:
        act.append({"time": inc.closed_at, "what": f"{inc.incident_id} {inc.status.lower()} - {inc.history[-1][1]}"})
from immunex import types as T  # noqa: E402
st.dataframe(pd.DataFrame([{"time": T.fmt_time(a["time"]), "what": a["what"]} for a in sorted(act, key=lambda a: -a["time"])]),
             width="stretch", hide_index=True)
