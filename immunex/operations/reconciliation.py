"""Turning verified counts into safe WMS corrections.

Rules we enforce (all of them are tested):
  * only counted (observed) records get corrected, never inferred ones
  * equal and opposite differences on the same SKU that belong to one confirmed movement
    hypothesis become ONE paired correction (net change 0), applied atomically
  * a record with a fresh unconfirmed transfer is put on HOLD (it may just be syncing)
  * approval needs the supervisor or admin role
  * the stock version must be the same as when it was counted, otherwise the count is stale
  * every correction has an idempotency key, applying it twice is impossible
Equal and opposite differences do not PROVE the transfer happened. The correction fixes the
verified quantities, the cause stays whatever the evidence says.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from immunex.simulator.recorded_state import DuplicateCorrection, StaleObservation

APPROVER_ROLES = {"supervisor", "admin"}
PAIRABLE = {"UNCONFIRMED_TRANSFER", "PARTIAL_TRANSFER", "ADJACENT_MISPLACEMENT"}


@dataclass
class Proposal:
    proposal_id: str
    kind: str
    sku: str
    lines: list                 # [{rec, before, observed, expected_version, obs_id}]
    incident_id: str | None
    cause: str
    reason: str
    evidence: list
    idem_key: str
    created_at: float
    status: str = "PENDING"
    note: str = ""
    history: list = field(default_factory=list)

    @property
    def net_change(self) -> int:
        return int(sum(l["observed"] - l["before"] for l in self.lines))

    def records(self):
        return [l["rec"] for l in self.lines]


def _key(lines) -> str:
    raw = "|".join(sorted(f"{l['rec'][0]}@{l['rec'][1]}:{l['obs_id']}" for l in lines))
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


class ReconciliationService:
    def __init__(self, wms, db, sync_check):
        self.wms = wms
        self.db = db
        self.sync_check = sync_check
        self._n = 0
        self.applied = 0
        self.rejected_stale = 0
        self.rejected_role = 0
        self.duplicates_blocked = 0

    def _new_id(self):
        self._n += 1
        return f"ADJ-{self._n:05d}"

    def propose(self, observations, t, links=None) -> list:
        """observations: Observation list from this session. links: rec -> (incident_id, [confirmed hyps])."""
        links = links or {}
        latest = {}
        for o in observations:
            latest[o.rec] = o
        bad = {r: o for r, o in latest.items() if o.diff != 0}
        used, out = set(), []
        # paired corrections first
        for rec, o in sorted(bad.items()):
            if rec in used:
                continue
            inc_id, hyps = links.get(rec, (None, []))
            for h in hyps:
                if h.kind not in PAIRABLE or h.status != "CONFIRMED":
                    continue
                recs = [tuple(c.split(":", 1)[1].rsplit(":", 1)) for c in h.checks if c.startswith("COUNT:")]
                if len(recs) != 2 or rec not in recs:
                    continue
                other = recs[0] if recs[1] == rec else recs[1]
                if other in used or other not in bad:
                    continue
                o2 = bad[other]
                if o.diff + o2.diff == 0 and rec[0] == other[0]:
                    lines = [self._line(o), self._line(o2)]
                    out.append(self._make("PAIRED_TRANSFER_CORRECTION", rec[0], lines, inc_id, h.kind,
                                          f"verified {o.diff:+d} at {rec[1]} and {o2.diff:+d} at {other[1]}, net 0", h.support_ids, t))
                    used |= {rec, other}
                    break
        for rec, o in sorted(bad.items()):
            if rec in used:
                continue
            inc_id, hyps = links.get(rec, (None, []))
            cause = next((h.kind for h in hyps if h.status == "CONFIRMED"), "UNKNOWN")
            out.append(self._make("ADJUSTMENT", rec[0], [self._line(o)], inc_id, cause,
                                  f"verified count {o.observed} vs recorded {o.recorded} ({o.diff:+d})", [], t))
        for p in out:
            held = [l["rec"] for l in p.lines if self.sync_check(l["rec"])]
            if held:
                p.status = "HELD"
                p.note = "fresh unconfirmed transfer on " + ", ".join(f"{r[0]}@{r[1]}" for r in held) + " - waiting for sync"
        return out

    def _line(self, o):
        return {"rec": o.rec, "before": o.recorded, "observed": o.observed, "expected_version": o.version, "obs_id": o.obs_id}

    def _make(self, kind, sku, lines, inc_id, cause, reason, evidence, t):
        return Proposal(self._new_id(), kind, sku, lines, inc_id, cause, reason, list(evidence), _key(lines), t)

    def approve(self, p: Proposal, role: str, user: str, t: float) -> Proposal:
        if role not in APPROVER_ROLES:
            self.rejected_role += 1
            p.history.append((t, f"rejected: role '{role}' cannot approve"))
            self.db.log(t, role, "APPROVE_REJECTED_ROLE", p.proposal_id)
            return p
        if p.status == "APPLIED":
            self.duplicates_blocked += 1
            p.history.append((t, "already applied, nothing done"))
            return p
        if p.status not in ("PENDING",):
            p.history.append((t, f"cannot approve a {p.status} proposal"))
            return p
        lines = [(l["rec"], l["expected_version"], l["observed"]) for l in p.lines]
        meta = {"kind": p.kind, "incident_id": p.incident_id, "reason": p.reason, "approved_by": user, "role": role,
                "evidence": p.evidence + [l["obs_id"] for l in p.lines]}
        try:
            self.wms.apply_correction(p.proposal_id, p.idem_key, lines, meta, t)
            p.status = "APPLIED"
            self.applied += 1
            p.history.append((t, f"applied by {user} ({role})"))
            self.db.log(t, role, "CORRECTION_APPLIED", p.proposal_id, {"net": p.net_change})
        except StaleObservation as exc:
            p.status = "REJECTED_STALE"
            self.rejected_stale += 1
            p.note = str(exc) + " - recount needed"
            p.history.append((t, p.note))
            self.db.log(t, role, "CORRECTION_REJECTED_STALE", p.proposal_id)
        except DuplicateCorrection as exc:
            p.status = "DUPLICATE"
            self.duplicates_blocked += 1
            p.note = str(exc)
            p.history.append((t, p.note))
        return p
