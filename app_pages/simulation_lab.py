import pandas as pd
import streamlit as st

from app_pages.common import header, reset_world
from immunex import types as T
from immunex.demo.world import STORY_SKU

w = header("Simulation Lab", "Drive the clock, inject faults, and peek at the evaluator-only ground truth.")
eng = w.eng

c = st.columns(5)
if c[0].button("+1 hour", width="stretch"):
    w.advance(60)
    st.rerun()
if c[1].button("+4 hours", width="stretch"):
    w.advance(240)
    st.rerun()
if c[2].button("Next audit (GIRA runs it)", width="stretch"):
    w.auto_day()
    st.rerun()
if c[3].button("Refresh analysis", width="stretch"):
    w.analyse()
    st.rerun()
if c[4].button("Reset demo", width="stretch"):
    reset_world(w.dataset if w.dataset != "imported" else "synthetic")
    st.rerun()

recs = sorted(eng.universe)
skus = sorted({r[0] for r in recs})
bins = sorted(w.profile.bins)
st.subheader("Inject a fault")
t1, t2, t3, t4 = st.tabs(["Hidden transfer", "Failed pick", "Duplicate receipt", "Wrong-bin putaway"])
with t1:
    st.caption("Stock physically moves, the transfer is started in the WMS but never confirmed. The proposal's A12 -> B08 story.")
    a = st.columns(5)
    sku = a[0].selectbox("SKU", skus, index=skus.index(STORY_SKU) if STORY_SKU in skus else 0, key="ht_sku")
    src = a[1].selectbox("From", bins, index=bins.index("A12") if "A12" in bins else 0, key="ht_src")
    dst = a[2].selectbox("To", bins, index=bins.index("B08") if "B08" in bins else 1, key="ht_dst")
    q = a[3].number_input("Qty", 1, 500, 20, key="ht_q")
    scan = a[4].toggle("Destination scan", True)
    if st.button("Inject hidden transfer"):
        try:
            ref = eng.inject_hidden_transfer(sku, src, dst, q, scan)
            w.note(f"injected hidden transfer {ref}: {q} x {sku} {src} -> {dst}")
            st.success(f"Injected {ref}. Advance the clock past the 30 min grace period, then try a pick from {src}.")
        except ValueError as exc:
            st.error(str(exc))
with t2:
    a = st.columns(3)
    sku = a[0].selectbox("SKU", skus, index=skus.index(STORY_SKU) if STORY_SKU in skus else 0, key="fp_sku")
    b = a[1].selectbox("Bin", bins, index=bins.index("A12") if "A12" in bins else 0, key="fp_bin")
    q = a[2].number_input("Requested qty", 1, 500, 50, key="fp_q")
    if st.button("Send the order to the picker"):
        oid, picked, stt = eng.inject_pick(sku, b, q)
        w.note(f"order {oid}: asked {q} from {sku}@{b}, picked {picked} ({stt})")
        w.analyse()
        (st.error if stt == "SHORT" else st.success)(f"{oid}: picked {picked} of {q} -> {stt}")
with t3:
    a = st.columns(3)
    sku = a[0].selectbox("SKU", skus, key="dr_sku")
    b = a[1].selectbox("Bin", bins, key="dr_bin")
    q = a[2].number_input("Qty", 1, 500, 30, key="dr_q")
    if st.button("Post a receipt twice"):
        ref = eng.inject_duplicate_receipt(sku, b, q)
        w.note(f"duplicate receipt {ref} into {sku}@{b}")
        st.success(f"{ref} will show up twice in the ledger.")
with t4:
    a = st.columns(4)
    sku = a[0].selectbox("SKU", skus, key="wb_sku")
    b = a[1].selectbox("Intended bin", bins, key="wb_bin")
    nbs = w.profile.adjacency.get(b, []) or bins
    act = a[2].selectbox("Actually put in", nbs, key="wb_act")
    q = a[3].number_input("Qty", 1, 500, 12, key="wb_q")
    if st.button("Misplace a putaway"):
        ref = eng.inject_wrong_bin(sku, b, act, q)
        w.note(f"wrong-bin putaway {ref}: meant {b}, landed in {act}")
        st.success(f"{ref}: WMS says {b}, stock is in {act}.")

st.subheader("Block a location")
bb = st.multiselect("Blocked bins (manual inspections not allowed)", bins, default=sorted(eng.blocked_extra))
eng.blocked_extra = set(bb)

with st.expander("Ground truth view - evaluator only, the planner never sees this", expanded=False):
    st.caption("Shown for the demo and for checking results. None of the IMMUNEX modules read these numbers.")
    iri, bad, n = w.iri()
    st.metric("Location-level inaccuracy right now", f"{iri:.1f}%", f"{bad} of {n} tracked records wrong")
    mism = [r for r in recs if eng.wms.get(r) != eng.ground_truth(r)]
    st.dataframe(pd.DataFrame(w.truth_vs_wms(mism[:200])), hide_index=True, width="stretch")
    faults = eng.truth.faults
    st.dataframe(pd.DataFrame([{"fault": f.fault_id, "type": f.kind, "at": T.fmt_time(f.time), "records": ", ".join(f"{s}@{b}" for s, b in f.records)}
                               for f in faults if f.time <= eng.now][-30:][::-1]), hide_index=True, width="stretch")

st.subheader("Lab log")
st.dataframe(pd.DataFrame([{"time": T.fmt_time(t), "what": m} for t, m in w.log][::-1]), hide_index=True, width="stretch")
