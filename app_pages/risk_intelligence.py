import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app_pages import ui
from app_pages.common import page
from immunex.intelligence.risk_model import PARAM_NAMES

w = page("Risk Intelligence", "Danger and safe signals per record, and how the model weighs them.", "Intelligence")
eng = w.eng
m = eng.model
thr = eng.cfg["risk"]["open_threshold"]
rows = w.risk_table()

ui.stats([
    ui.stat("Model version", m.version, "cpu", "teal", "refits daily from verified counts"),
    ui.stat("Training samples", f"{m.n_train:,}", "database", "violet", "counts with a known outcome"),
    ui.stat("Verified discrepancies", f"{m.n_pos:,}", "alert", "coral", "positives in training",
            progress=100 * m.n_pos / max(1, m.n_train), meta=("positive rate", f"{100 * m.n_pos / max(1, m.n_train):.1f}%")),
    ui.stat("Records above alert line", sum(1 for r in rows if r["risk"] >= thr), "target", "amber", f"threshold {thr}"),
])

a, b = st.columns([1, 1.35], gap="medium")
with a:
    with ui.card("weights"):
        ui.section("How the model weighs evidence", "Red pushes the score up, green pulls it down. w, u ≥ 0 by construction.", ico="pulse")
        pc = m.params()
        names = PARAM_NAMES[1:]
        vals = [pc[k] if k not in ("verified_count", "completed_movement") else -pc[k] for k in names]
        colors = [ui.SLATE] + [ui.CORAL] * 4 + [ui.GREEN] * 2
        fig = go.Figure(go.Bar(x=vals, y=[n.replace("_", " ") for n in names], orientation="h", marker_color=colors,
                               marker_line_width=0, text=[f"{v:+.2f}" for v in vals], textposition="outside"))
        ui.style_fig(fig, 300, legend=False)
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(title="effect on the logit")
        st.plotly_chart(fig, width="stretch")
        ui.html('<div class="ix-stat-sub">score = sigmoid( b0 + b<sub>m</sub>·missing + Σ w·danger − Σ u·safe ). Signals fade with a 24 h half-life, '
                'a count only reassures while nothing has touched the record since. It is a model score, not a calibrated probability.</div>')
with b:
    with ui.card("top"):
        ui.section("Most suspicious records right now", f"{len(rows)} records scored, highest first", ui.badge("live scores", "teal"), "target")
        df = pd.DataFrame(rows[:80])
        if not df.empty:
            st.dataframe(df, hide_index=True, width="stretch", height=380,
                         column_config={"risk": st.column_config.ProgressColumn("score", min_value=0.0, max_value=1.0, format="%.2f"),
                                        **{c: st.column_config.NumberColumn(c.replace("_", " "), format="%.2f") for c in
                                           ["failed_pick", "overdue_transfer", "duplicate_event", "incompatible_scan", "verified_count", "completed_movement", "missing_data"]}})

with ui.card("explain"):
    ui.section("Explain one record", "Pick a record, see each term's push or pull, then flip signals to see what would change. Nothing in the warehouse changes.", ico="search")
    opts = [f"{r['sku']} @ {r['bin']}" for r in rows[:200]]
    if opts:
        pick = st.selectbox("Record", opts, label_visibility="collapsed")
        sku, bn = [s.strip() for s in pick.split("@")]
        x = eng.feat_cache[(sku, bn)].copy()
        contrib = m.contributions(x)
        c1, c2, c3 = st.columns([0.7, 1.4, 1.2], gap="medium")
        with c1:
            s0 = m.score(x)
            tone = "red" if s0 >= thr else ("amber" if s0 >= 0.2 else "green")
            ui.html(f'<div class="ix-ring" style="--p:{100 * s0:.0f}"><div>{s0:.2f}<small>score</small></div></div>'
                    f'<div style="margin-top:10px">{ui.badge("alert" if s0 >= thr else ("watch" if s0 >= 0.2 else "calm"), tone)}</div>')
        with c2:
            items = sorted(((k, v) for k, v in contrib.items() if k != "intercept"), key=lambda kv: -abs(kv[1]))
            fig = go.Figure(go.Bar(x=[v for _, v in items], y=[k.replace("_", " ") for k, _ in items], orientation="h",
                                   marker_color=[ui.CORAL if v > 0 else (ui.GREEN if v < 0 else "#cfd9dc") for _, v in items]))
            ui.style_fig(fig, 230, legend=False)
            fig.update_yaxes(autorange="reversed")
            fig.update_xaxes(title=f"push on logit (intercept {contrib['intercept']:+.2f})")
            st.plotly_chart(fig, width="stretch")
        with c3:
            st.markdown("**What if?**")
            names = ["failed_pick", "overdue_transfer", "duplicate_event", "incompatible_scan", "verified_count", "completed_movement", "missing_data"]
            y = x.copy()
            tc = st.columns(2)
            for i, n in enumerate(names):
                if tc[i % 2].toggle(n.replace("_", " "), value=bool(x[i] > 0), key=f"wi_{n}"):
                    y[i] = x[i] if x[i] > 0 else 1.0
                else:
                    y[i] = 0.0
            s1 = m.score(y)
            d = s1 - s0
            ui.html(ui.stat("What-if score", f"{s1:.3f}", "zap", "violet", "same model, different evidence",
                            delta=f"{d:+.3f}", delta_tone="red" if d > 0 else "green"))

if m.history:
    with ui.card("history"):
        ui.section("Adaptive memory - model refits", "Each audit day the model refits on its own verified counts, pulled towards the initial fit.", ico="layers")
        h = pd.DataFrame([{"version": r["version"], "samples": r["n_train"], "positives": r["n_pos"],
                           **{k: round(v, 3) for k, v in r["params"].items()}} for r in m.history])
        st.dataframe(h, hide_index=True, width="stretch")
