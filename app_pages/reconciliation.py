import pandas as pd
import streamlit as st

from app_pages.common import header, rec_label
from immunex import types as T

w = header("Reconciliation", "Verified counts become correction proposals. A supervisor approves, the mock WMS checks versions.")
eng = w.eng

role = st.radio("You are acting as", ["worker", "inventory controller", "supervisor"], index=2, horizontal=True,
                help="Demo roles, there is no real login in this prototype.")
role_key = {"worker": "worker", "inventory controller": "controller", "supervisor": "supervisor"}[role]

props = [p for p in eng.proposals if p.status in ("PENDING", "HELD", "REJECTED_STALE")]
if not props:
    st.info("No open proposals. Run an inspection session first.")
for p in props:
    with st.container(border=True):
        st.markdown(f"#### {p.proposal_id} · {p.kind.replace('_', ' ').lower()} · {p.status}")
        st.caption(f"SKU {p.sku} · incident {p.incident_id or '-'} · cause on file: {p.cause} · net change {p.net_change:+d}")
        st.dataframe(pd.DataFrame([{"record": rec_label(l["rec"]), "WMS before": l["before"], "counted": l["observed"],
                                    "after": l["observed"], "change": l["observed"] - l["before"], "counted at version": l["expected_version"],
                                    "version now": eng.wms.version(l["rec"]), "observation": l["obs_id"]} for l in p.lines]),
                     hide_index=True, width="stretch")
        st.write(p.reason)
        if p.kind == "PAIRED_TRANSFER_CORRECTION":
            st.caption("This is a ledger fix only, nobody has to move stock again. Equal and opposite differences support the "
                       "transfer explanation but do not prove it.")
        if p.note:
            st.warning(p.note)
        c = st.columns(3)
        if p.status == "PENDING":
            if c[0].button("Approve", key=f"ap_{p.proposal_id}", type="primary"):
                eng.approve(p, role_key, f"demo-{role_key}")
                eng._update_incidents_after([o for o in eng.observations if o.obs_id in {l["obs_id"] for l in p.lines}], [p])
                w.note(f"{p.proposal_id}: {p.status} ({role})")
                st.rerun()
            if c[1].button("Simulate a receipt into this bin first", key=f"st_{p.proposal_id}",
                           help="Shows why counts go stale: stock moves after the count, approval must be refused."):
                l = p.lines[0]
                eng.inject_receipt(l["rec"][0], l["rec"][1], 5)
                w.note(f"5 units received into {rec_label(l['rec'])} after it was counted")
                st.rerun()
        if p.history:
            for t, m in p.history:
                st.write(f"`{T.fmt_time(t)}` {m}")

st.subheader("Correction history (from the SQLite ledger)")
rows = eng.db.query("SELECT c.correction_id, c.kind, c.reason, c.approved_by, c.role, c.applied_at, l.sku, l.bin, l.before_qty, l.after_qty "
                    "FROM corrections c JOIN correction_lines l ON l.correction_id = c.correction_id ORDER BY c.applied_at DESC")
st.dataframe(pd.DataFrame([{"correction": r[0], "type": r[1], "why": r[2], "approved by": r[3], "role": r[4], "at": T.fmt_time(r[5]),
                            "record": f"{r[6]} @ {r[7]}", "before": r[8], "after": r[9]} for r in rows]), hide_index=True, width="stretch")
log = eng.db.query("SELECT t, role, action, target FROM audit_log ORDER BY id DESC LIMIT 30")
with st.expander("Audit log"):
    st.dataframe(pd.DataFrame([{"at": T.fmt_time(r[0]), "role": r[1], "action": r[2], "target": r[3]} for r in log]), hide_index=True, width="stretch")
