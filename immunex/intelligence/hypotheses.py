"""Incidents and competing explanations (hypotheses).

An incident is anchored on one SKU-bin record. For each incident we walk the temporal graph
around the anchor and fill a handful of fixed templates:

  UNCONFIRMED_TRANSFER     count source + destination   (source expected short, destination over)
  PARTIAL_TRANSFER         count source + destination   (both expected off, sign unknown)
  ADJACENT_MISPLACEMENT    count intended bin + neighbour
  DUPLICATE_POSTING        count the bin + review the receipt reference
  LOCAL_QUANTITY_MISMATCH  count the bin
  UNKNOWN                  kept visible, never optimised (no test bundle)

Score z_h = 2 * (#distinct supporting evidence types - #distinct contradicting types),
q = softmax(z) over the incident (unknown has z = 0), p_h = r_i * q_h, value_h = p_h * L_i
with L_i = 1 + min(4, open orders). These are planning weights, not probabilities of a cause.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from immunex import types as T

UNCONFIRMED = "UNCONFIRMED_TRANSFER"
PARTIAL = "PARTIAL_TRANSFER"
ADJACENT = "ADJACENT_MISPLACEMENT"
DUPLICATE = "DUPLICATE_POSTING"
LOCAL = "LOCAL_QUANTITY_MISMATCH"
UNKNOWN = "UNKNOWN"
REVIEW_EXPECT = 2


@dataclass
class Incident:
    incident_id: str
    anchor: tuple
    opened_at: float
    reason: str
    risk: float
    status: str = "OPEN"
    orders: int = 0
    hypotheses: list = field(default_factory=list)
    history: list = field(default_factory=list)
    closed_at: float | None = None
    r_plan: float = 0.0

    def log(self, t, msg):
        self.history.append((t, msg))

    @property
    def importance(self) -> int:
        return 1 + min(4, self.orders)


class IncidentBook:
    def __init__(self):
        self.open: dict = {}
        self.all: dict = {}
        self._n = 0

    def open_or_touch(self, anchor, t, reason, risk):
        inc = self.open.get(anchor)
        if inc is not None:
            inc.risk = max(inc.risk, risk)
            if reason == "failed_pick" and inc.reason != "failed_pick":
                inc.reason = "failed_pick"
                inc.log(t, "new failed pick on this record")
            return inc, False
        self._n += 1
        inc = Incident(f"INC-{self._n:04d}", anchor, t, reason, risk)
        inc.log(t, f"opened ({reason}, risk {risk:.2f})")
        self.open[anchor] = inc
        self.all[inc.incident_id] = inc
        return inc, True

    def close(self, inc: Incident, status: str, t: float, note: str):
        inc.status = status
        inc.closed_at = t
        inc.log(t, note)
        self.open.pop(inc.anchor, None)


@dataclass
class Hypothesis:
    hyp_id: str
    incident_id: str
    kind: str
    checks: list
    expect: dict
    support_types: set = field(default_factory=set)
    contradict_types: set = field(default_factory=set)
    support_ids: list = field(default_factory=list)
    contradict_ids: list = field(default_factory=list)
    explanation: str = ""
    z: float = 0.0
    q: float = 0.0
    p: float = 0.0
    value: float = 0.0
    status: str = "UNVERIFIED"

    @property
    def testable(self) -> bool:
        return self.kind != UNKNOWN and bool(self.checks)

    def to_dict(self):
        return {"hypothesis_id": self.hyp_id, "incident_id": self.incident_id, "type": self.kind,
                "supporting_evidence": sorted(self.support_types), "contradicting_evidence": sorted(self.contradict_types),
                "supporting_event_ids": list(self.support_ids), "contradicting_event_ids": list(self.contradict_ids),
                "required_checks": list(self.checks), "z": self.z, "q": round(self.q, 4), "value": round(self.value, 4),
                "status": self.status, "explanation": self.explanation}


def score(hyps: list, r_i: float, L_i: int):
    if not hyps:
        return
    z = np.array([2.0 * (len(h.support_types) - len(h.contradict_types)) if h.kind != UNKNOWN else 0.0 for h in hyps])
    e = np.exp(z - z.max())
    q = e / e.sum()
    for h, zz, qq in zip(hyps, z, q):
        h.z, h.q = float(zz), float(qq)
        h.p = float(r_i * qq)
        h.value = h.p * L_i if h.testable else 0.0


def generate(inc: Incident, retrieval, ctx, use_graph: bool = True) -> list:
    """ctx needs: t, wms, store, adjacency, grace, last_obs, risk_of(rec)."""
    s, b = anchor = inc.anchor
    t = ctx.t
    wms = ctx.wms
    evs = retrieval.events if use_graph else [e for e in retrieval.events if anchor in e.records()]
    shorts = defaultdict(list)
    scans = defaultdict(list)
    putaways = defaultdict(list)
    refs = defaultdict(list)
    starts = []
    for e in evs:
        if e.kind == T.PICK and e.status == "SHORT":
            shorts[(e.sku, e.bin)].append(e)
        elif e.kind == T.SCAN:
            scans[(e.sku, e.bin)].append(e)
        elif e.kind in (T.RECEIPT, T.RETURN):
            putaways[(e.sku, e.bin)].append(e)
            if e.kind == T.RECEIPT:
                refs[((e.sku, e.bin), e.ref)].append(e)
        elif e.kind == T.TRANSFER_START:
            starts.append(e)

    hyps = []
    notes = []
    n = 0

    def new(kind, checks, expect, sup, sup_ids, con=(), con_ids=(), text=""):
        nonlocal n
        n += 1
        hyps.append(Hypothesis(f"HYP-{inc.incident_id}-{n:02d}", inc.incident_id, kind, list(checks), dict(expect),
                               set(sup), set(con), list(dict.fromkeys(sup_ids)), list(dict.fromkeys(con_ids)), text))

    anchor_short = shorts.get(anchor, [])
    if use_graph:
        # 1) transfers touching the anchor
        for e in starts:
            if e.src != b and e.dst != b:
                continue
            if e.dst is None:
                notes.append(f"transfer {e.ref} has no destination in the feed")
                continue
            src, dst = (s, e.src), (s, e.dst)
            cs, cd = T.count_check_id(src), T.count_check_id(dst)
            if not ctx.store.is_confirmed(e.ref, t):
                if t - e.event_time <= ctx.grace:
                    continue        # still inside the grace period, just watch it
                sup, ids = {"overdue_transfer"}, [e.event_id]
                dscan = [x for x in scans.get(dst, []) if x.event_time >= e.event_time]
                if dscan:
                    sup.add("destination_scan")
                    ids += [x.event_id for x in dscan]
                ss = [x for x in shorts.get(src, []) if x.event_time >= e.event_time]
                if ss:
                    sup.add("failed_pick_at_source")
                    ids += [x.event_id for x in ss]
                con, cids = set(), []
                lo = ctx.last_obs.get(src)
                if lo and lo[0] >= e.event_time and lo[1]:
                    con.add("source_count_matched")
                new(UNCONFIRMED, [cs, cd], {cs: -1, cd: +1}, sup, ids, con, cids,
                    f"transfer {e.ref} ({e.qty} units {e.src} -> {e.dst}) never got confirmed")
            else:
                fps = [x for r in (src, dst) for x in shorts.get(r, []) if x.event_time >= e.event_time]
                if fps:
                    new(PARTIAL, [cs, cd], {cs: 0, cd: 0}, {"completed_transfer", "failed_pick_after_move"},
                        [e.event_id] + [x.event_id for x in fps], text=f"transfer {e.ref} was confirmed but a later pick came up short; moved qty may differ")

        # 2) adjacent bins
        ca = T.count_check_id(anchor)
        for nb in ctx.adjacency.get(b, []):
            nrec = (s, nb)
            cn = T.count_check_id(nrec)
            nscan = [x for x in scans.get(nrec, []) if wms.get(nrec) <= 0]
            if wms.get(anchor) > 0:
                # anchor is where the stock *should* be, neighbour is where it may have gone
                sup, ids = set(), []
                if nscan:
                    sup.add("neighbour_scan")
                    ids += [x.event_id for x in nscan]
                if putaways.get(anchor):
                    sup.add("recent_putaway_into_anchor")
                    ids += [x.event_id for x in putaways[anchor][-2:]]
                if anchor_short:
                    sup.add("failed_pick")
                    ids += [x.event_id for x in anchor_short]
                if nscan or (putaways.get(anchor) and anchor_short):
                    new(ADJACENT, [ca, cn], {ca: -1, cn: +1}, sup, ids,
                        text=f"stock meant for {b} may sit in neighbouring bin {nb}")
            elif scans.get(anchor) and putaways.get(nrec):
                # anchor is an unrecorded spot where the item got scanned, neighbour had the putaway
                sup = {"scan_at_unrecorded_location", "recent_putaway_into_neighbour"}
                ids = [x.event_id for x in scans[anchor]] + [x.event_id for x in putaways[nrec][-2:]]
                new(ADJACENT, [cn, ca], {cn: -1, ca: +1}, sup, ids,
                    text=f"stock put away to {nb} may have landed in {b}")

        # 3) duplicate receipt references
        for (rec, ref), lst in refs.items():
            if rec == anchor and len(lst) >= 2:
                cr = T.review_check_id(ref)
                sup = {"duplicate_reference"} | ({"failed_pick"} if anchor_short else set())
                new(DUPLICATE, [ca, cr], {ca: -1, cr: REVIEW_EXPECT}, sup, [x.event_id for x in lst],
                    text=f"receipt {ref} was posted {len(lst)} times")

    # 4) local mismatch (always available)
    ca = T.count_check_id(anchor)
    sup, ids = set(), []
    if anchor_short:
        sup.add("failed_pick")
        ids += [x.event_id for x in anchor_short]
    if scans.get(anchor) and wms.get(anchor) <= 0:
        sup.add("incompatible_scan")
        ids += [x.event_id for x in scans[anchor]]
    if inc.risk >= ctx.threshold:
        sup.add("high_risk_score")
    new(LOCAL, [ca], {ca: 0}, sup, ids, text=f"quantity at {b} may simply be wrong (no movement explanation needed)")

    # 5) unknown stays visible
    new(UNKNOWN, [], {}, set(), [], text="not enough evidence to name a cause" + (f" ({'; '.join(notes)})" if notes else ""))

    # drop exact duplicates inside one incident
    seen, out = set(), []
    for h in hyps:
        key = (h.kind, tuple(sorted(h.checks)))
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    r_i = max([inc.risk] + [ctx.risk_of(T.parse_check_id(c)[1]) for h in out for c in h.checks if c.startswith("COUNT:")])
    inc.r_plan = r_i
    score(out, r_i, inc.importance)
    return out
