import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app_pages.common import header
from immunex.intelligence.risk_model import PARAM_NAMES

w = header("Risk Intelligence", "Danger and safe signals per record, and how the model weighs them.")
eng = w.eng
m = eng.model

st.markdown("Score = sigmoid( b0 + b_m·missing + Σ w·danger − Σ u·safe ), with w, u ≥ 0. Danger pushes up, safe evidence "
            "pulls down, a count only reassures while nothing has touched the record since. Signals fade with a 24 h half-life.")
c = st.columns(4)
c[0].metric("Model version", m.version)
c[1].metric("Training samples", m.n_train)
c[2].metric("Verified discrepancies in training", m.n_pos)
c[3].metric("Alert threshold", eng.cfg["risk"]["open_threshold"])

pc = m.params()
fig = go.Figure(go.Bar(x=[pc[k] if k not in ("verified_count", "completed_movement") else -pc[k] for k in PARAM_NAMES[1:]],
                       y=PARAM_NAMES[1:], orientation="h",
                       marker_color=["#64748b"] + ["#dc2626"] * 4 + ["#16a34a"] * 2))
fig.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), xaxis_title="effect on the logit (safe shown negative)", plot_bgcolor="white")
st.plotly_chart(fig, width="stretch")

st.subheader("Most suspicious records right now")
rows = w.risk_table()
df = pd.DataFrame(rows[:60])
if not df.empty:
    st.dataframe(df.style.format({c: "{:.2f}" for c in df.columns if df[c].dtype == float}).background_gradient(subset=["risk"], cmap="OrRd"),
                 width="stretch", height=360, hide_index=True)

st.subheader("Explain one record")
opts = [f"{r['sku']} @ {r['bin']}" for r in rows[:200]]
if opts:
    pick = st.selectbox("Record", opts)
    sku, b = [s.strip() for s in pick.split("@")]
    rec = (sku, b)
    x = eng.feat_cache[rec].copy()
    contrib = m.contributions(x)
    cc = st.columns([2, 3])
    with cc[0]:
        st.metric("Score", f"{m.score(x):.3f}")
        st.dataframe(pd.DataFrame({"term": list(contrib), "contribution to logit": [round(v, 3) for v in contrib.values()]}),
                     hide_index=True, width="stretch")
    with cc[1]:
        st.markdown("**What if?** flip a signal and see how the score reacts (does not change the warehouse).")
        names = ["failed_pick", "overdue_transfer", "duplicate_event", "incompatible_scan", "verified_count", "completed_movement", "missing_data"]
        y = x.copy()
        cols = st.columns(2)
        for i, n in enumerate(names):
            if cols[i % 2].toggle(n, value=bool(x[i] > 0), key=f"wi_{n}"):
                y[i] = max(x[i], 1.0) if x[i] == 0 else x[i]
            else:
                y[i] = 0.0
        st.metric("What-if score", f"{m.score(y):.3f}", delta=f"{m.score(y) - m.score(x):+.3f}")

if m.history:
    st.subheader("Model refits (adaptive memory)")
    h = pd.DataFrame([{"version": r["version"], "samples": r["n_train"], "positives": r["n_pos"], **r["params"]} for r in m.history])
    st.dataframe(h, width="stretch", hide_index=True)
del np
