import pandas as pd
import streamlit as st

from app_pages import ui
from app_pages.common import page, reset_world
from immunex import types as T
from immunex.demo.world import STORY_SKU

w = page("Simulation Lab", "Drive the clock, inject faults, and peek at the evaluator-only ground truth.", "Research")
eng = w.eng

with ui.card("clock", "teal"):
    ui.section("Warehouse clock", f"Now {T.fmt_time(w.now)}. Background traffic keeps running as time moves.", ico="clock")
    c = st.columns(5, gap="small")
    if c[0].button("+1 hour", width="stretch", icon=":material/schedule:"):
        w.advance(60)
        st.rerun()
    if c[1].button("+4 hours", width="stretch", icon=":material/fast_forward:"):
        w.advance(240)
        st.rerun()
    if c[2].button("Run next audit", width="stretch", type="primary", icon=":material/play_arrow:"):
        w.auto_day()
        st.rerun()
    if c[3].button("Refresh analysis", width="stretch", icon=":material/refresh:"):
        w.analyse()
        st.rerun()
    if c[4].button("Reset demo", width="stretch", icon=":material/restart_alt:"):
        reset_world(w.dataset if w.dataset != "imported" else "synthetic")
        st.rerun()

recs = sorted(eng.universe)
skus = sorted({r[0] for r in recs})
bins = sorted(w.profile.bins)
left, right = st.columns([1.5, 1], gap="medium")
with left:
    with ui.card("inject"):
        ui.section("Inject a fault", "Each one changes physical stock and/or the WMS feed the way a real mistake would.", ico="zap")
        t1, t2, t3, t4 = st.tabs(["Hidden transfer", "Failed pick", "Duplicate receipt", "Wrong-bin putaway"])
        with t1:
            st.caption("Stock moves, the transfer is started in the WMS but never confirmed. The A12 → B08 story from our proposal.")
            a = st.columns([1.2, 1, 1, 0.8])
            sku = a[0].selectbox("SKU", skus, index=skus.index(STORY_SKU) if STORY_SKU in skus else 0, key="ht_sku")
            src = a[1].selectbox("From", bins, index=bins.index("A12") if "A12" in bins else 0, key="ht_src")
            dst = a[2].selectbox("To", bins, index=bins.index("B08") if "B08" in bins else 1, key="ht_dst")
            q = a[3].number_input("Qty", 1, 500, 20, key="ht_q")
            scan = st.toggle("Someone scans the product at the destination", True)
            if st.button("Inject hidden transfer", type="primary"):
                try:
                    ref = eng.inject_hidden_transfer(sku, src, dst, q, scan)
                    w.note(f"injected hidden transfer {ref}: {q} x {sku} {src} -> {dst}")
                    st.success(f"Injected {ref}. Move the clock past the 30 min grace period, then try a pick from {src}.")
                except ValueError as exc:
                    st.error(str(exc))
        with t2:
            a = st.columns([1.2, 1, 0.8])
            sku = a[0].selectbox("SKU", skus, index=skus.index(STORY_SKU) if STORY_SKU in skus else 0, key="fp_sku")
            b = a[1].selectbox("Bin", bins, index=bins.index("A12") if "A12" in bins else 0, key="fp_bin")
            q = a[2].number_input("Requested qty", 1, 500, 50, key="fp_q")
            if st.button("Send the order to the picker", type="primary"):
                oid, picked, stt = eng.inject_pick(sku, b, q)
                w.note(f"order {oid}: asked {q} from {sku}@{b}, picked {picked} ({stt})")
                w.analyse()
                (st.error if stt == "SHORT" else st.success)(f"{oid}: picked {picked} of {q} → {stt}")
        with t3:
            a = st.columns([1.2, 1, 0.8])
            sku = a[0].selectbox("SKU", skus, key="dr_sku")
            b = a[1].selectbox("Bin", bins, key="dr_bin")
            q = a[2].number_input("Qty", 1, 500, 30, key="dr_q")
            if st.button("Post a receipt twice", type="primary"):
                ref = eng.inject_duplicate_receipt(sku, b, q)
                w.note(f"duplicate receipt {ref} into {sku}@{b}")
                st.success(f"{ref} will show up twice in the ledger.")
        with t4:
            a = st.columns([1.2, 1, 1, 0.8])
            sku = a[0].selectbox("SKU", skus, key="wb_sku")
            b = a[1].selectbox("Intended bin", bins, key="wb_bin")
            nbs = w.profile.adjacency.get(b, []) or bins
            act = a[2].selectbox("Actually put in", nbs, key="wb_act")
            q = a[3].number_input("Qty", 1, 500, 12, key="wb_q")
            if st.button("Misplace a putaway", type="primary"):
                ref = eng.inject_wrong_bin(sku, b, act, q)
                w.note(f"wrong-bin putaway {ref}: meant {b}, landed in {act}")
                st.success(f"{ref}: WMS says {b}, stock is in {act}.")
    with ui.card("block"):
        ui.section("Block a location", "Blocked bins are never planned for manual counts (safety first).", ico="lock")
        bb = st.multiselect("Blocked bins", bins, default=sorted(eng.blocked_extra), label_visibility="collapsed")
        eng.blocked_extra = set(bb)

with right:
    with ui.card("log"):
        ui.section("Lab log", "Everything you did in this session", ico="clipboard")
        ui.html('<div class="ix-time">' + "".join(f'<div class="ix-time-i">{ui.esc(m)}<div class="w">{T.fmt_time(t)}</div></div>'
                                                  for t, m in w.log[::-1][:14]) + "</div>")

with ui.card("truth", "warn"):
    iri, bad, n = w.iri()
    ui.section("Ground truth · evaluator only", "Shown for the demo and for checking results. None of the IMMUNEX modules read these numbers.",
               ui.badge("not visible to the planner", "coral"), "eye")
    with st.expander(f"Open the ground truth view ({bad} of {n} tracked records currently wrong, {iri:.1f}%)"):
        ui.stats([ui.stat("Location-level inaccuracy now", f"{iri:.1f}%", "target", "coral", f"{bad} of {n} records", progress=iri, meta=("", "")),
                  ui.stat("Faults injected so far", sum(1 for f in eng.truth.faults if f.time <= eng.now), "zap", "amber", "background + yours")], cols=2)
        mism = [r for r in recs if eng.wms.get(r) != eng.ground_truth(r)]
        st.dataframe(pd.DataFrame(w.truth_vs_wms(mism[:200])), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame([{"fault": f.fault_id, "type": f.kind.replace("_", " ").lower(), "at": T.fmt_time(f.time),
                                    "records": ", ".join(f"{s}@{b}" for s, b in f.records)}
                                   for f in eng.truth.faults if f.time <= eng.now][-30:][::-1]), hide_index=True, width="stretch")
