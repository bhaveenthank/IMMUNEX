import pandas as pd
import streamlit as st

from app_pages import ui
from app_pages.common import page, rec_label
from immunex import types as T

w = page("Reconciliation", "Verified counts become correction proposals. A supervisor approves, the mock WMS checks versions.", "Operations")
eng = w.eng

props_all = eng.proposals
ui.stats([
    ui.stat("Waiting for approval", sum(p.status == "PENDING" for p in props_all), "clipboard", "amber", "need a supervisor"),
    ui.stat("On sync hold", sum(p.status == "HELD" for p in props_all), "clock", "violet", "fresh transfer, may still sync"),
    ui.stat("Applied", eng.recon.applied, "check", "green", "atomic, versioned, logged"),
    ui.stat("Blocked by safeguards", eng.recon.rejected_stale + eng.recon.rejected_role + eng.recon.duplicates_blocked, "shield", "red",
            f"{eng.recon.rejected_stale} stale · {eng.recon.rejected_role} role · {eng.recon.duplicates_blocked} duplicate"),
])

with ui.card("role", "teal"):
    c1, c2 = st.columns([1.2, 2])
    with c1:
        role = st.segmented_control("You are acting as", ["worker", "inventory controller", "supervisor"], default="supervisor",
                                    help="Demo roles, there is no real login in this prototype.") or "supervisor"
    with c2:
        ui.html('<div class="ix-stat-sub" style="padding-top:26px">Only <b>supervisor</b> can approve. A correction is refused if the record changed after it was '
                'counted, or if the same correction was already applied.</div>')
role_key = {"worker": "worker", "inventory controller": "controller", "supervisor": "supervisor"}[role]

props = [p for p in props_all if p.status in ("PENDING", "HELD", "REJECTED_STALE")]
if not props:
    with ui.card("none"):
        ui.section("No open proposals", "Run an inspection session first, its counts end up here.", ico="check")
        st.page_link("app_pages/inspections.py", label="Go to the Inspection Console", icon=":material/barcode_scanner:")
for p in props:
    tone = "warn" if p.status != "PENDING" else ""
    with ui.card(f"prop-{p.proposal_id}", tone):
        ui.html(f'<div class="ix-sec"><div><h3>{ui.icon("file", 17, ui.TEAL)}<span class="ix-mono">{ui.esc(p.proposal_id)}</span> · '
                f'{ui.esc(p.kind.replace("_", " ").lower())}</h3><div class="d">SKU {ui.esc(p.sku)} · incident {ui.esc(p.incident_id or "-")} · '
                f'cause on file: {ui.esc(p.cause.replace("_", " ").lower())} · net change {p.net_change:+d}</div></div><div>{ui.status(p.status)}</div></div>')
        st.dataframe(pd.DataFrame([{"record": rec_label(l["rec"]), "WMS before": l["before"], "counted": l["observed"],
                                    "change": l["observed"] - l["before"], "counted at version": l["expected_version"],
                                    "version now": eng.wms.version(l["rec"]), "observation": l["obs_id"]} for l in p.lines]),
                     hide_index=True, width="stretch")
        st.caption(p.reason + (" · ledger fix only, nobody moves stock again. Equal and opposite differences support the transfer story but don't prove it."
                               if p.kind == "PAIRED_TRANSFER_CORRECTION" else ""))
        if p.note:
            st.warning(p.note)
        if p.status == "PENDING":
            c = st.columns([1, 1.6, 2])
            if c[0].button("Approve", key=f"ap_{p.proposal_id}", type="primary", width="stretch"):
                eng.approve(p, role_key, f"demo-{role_key}")
                eng._update_incidents_after([o for o in eng.observations if o.obs_id in {l["obs_id"] for l in p.lines}], [p])
                w.note(f"{p.proposal_id}: {p.status} ({role})")
                st.rerun()
            if c[1].button("Simulate a receipt into this bin first", key=f"st_{p.proposal_id}", width="stretch",
                           help="Shows why counts go stale: stock moves after the count, approval must be refused."):
                l = p.lines[0]
                eng.inject_receipt(l["rec"][0], l["rec"][1], 5)
                w.note(f"5 units received into {rec_label(l['rec'])} after it was counted")
                st.rerun()
        if p.history:
            ui.html('<div class="ix-time" style="margin-top:8px">' + "".join(f'<div class="ix-time-i">{ui.esc(m)}<div class="w">{T.fmt_time(t)}</div></div>'
                                                                             for t, m in p.history) + "</div>")

a, b = st.columns([1.5, 1], gap="medium")
with a:
    with ui.card("hist"):
        ui.section("Correction history", "Straight from the SQLite ledger", ico="database")
        rows = eng.db.query("SELECT c.correction_id, c.kind, c.reason, c.approved_by, c.role, c.applied_at, l.sku, l.bin, l.before_qty, l.after_qty "
                            "FROM corrections c JOIN correction_lines l ON l.correction_id = c.correction_id ORDER BY c.applied_at DESC")
        st.dataframe(pd.DataFrame([{"correction": r[0], "type": r[1].replace("_", " ").lower(), "approved by": r[3], "role": r[4], "at": T.fmt_time(r[5]),
                                    "record": f"{r[6]} @ {r[7]}", "before": r[8], "after": r[9], "why": r[2]} for r in rows]),
                     hide_index=True, width="stretch", height=300)
with b:
    with ui.card("audit"):
        ui.section("Audit log", "Every approval attempt, allowed or not", ico="shield")
        log = eng.db.query("SELECT t, role, action, target FROM audit_log ORDER BY id DESC LIMIT 30")
        tone = {"CORRECTION_APPLIED": "green", "CORRECTION_REJECTED_STALE": "red", "APPROVE_REJECTED_ROLE": "amber"}
        ui.html('<div class="ix-feed">' + "".join(
            f'<div class="ix-feed-i"><div><div class="t">{ui.badge(r[2].replace("_", " ").lower(), tone.get(r[2], "slate"))} '
            f'<span class="ix-mono">{ui.esc(r[3])}</span></div><div class="m">{T.fmt_time(r[0])} · role {ui.esc(r[1])}</div></div></div>' for r in log)
            + ("" if log else '<div class="ix-stat-sub">No actions yet.</div>') + "</div>")
