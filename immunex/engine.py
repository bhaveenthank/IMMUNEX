"""The IMMUNEX engine: replays a schedule, keeps the planner-side view, runs the pipeline.

Same class is used by the experiments, the tests and the Streamlit app, so whatever the app
shows is the exact code the benchmark measured.

What the planning code is allowed to touch: self.store, self.graph, self.wms, our own
observations, the layout. What it is NOT allowed to touch: self._truth (physical stock and the
fault registry). The only doors into _truth are count() and review(), i.e. a worker actually
going to look.
"""
from __future__ import annotations

import heapq
from collections import defaultdict

import numpy as np

from immunex import types as T
from immunex.intelligence import hypotheses as H
from immunex.intelligence.event_store import EventStore
from immunex.intelligence.graph import TemporalGraph
from immunex.intelligence.signals import record_features
from immunex.operations.reconciliation import ReconciliationService
from immunex.optimization.problem import Check
from immunex.optimization.replanning import InvestigationSession
from immunex.simulator.physical_state import PhysicalTruth
from immunex.simulator.recorded_state import MockWMS
from immunex.storage.database import Database

DEFAULT_FLAGS = {"use_graph": True, "replan": True, "feedback": True, "safe_signals": True}


class Engine:
    def __init__(self, profile, schedule, cfg, model, flags=None, db_path=":memory:"):
        self.profile = profile
        self.schedule = schedule
        self.cfg = cfg
        self.flags = {**DEFAULT_FLAGS, **(flags or {})}
        self._truth = PhysicalTruth(schedule.initial, list(schedule.faults))
        self.db = Database(db_path)
        self.wms = MockWMS(schedule.initial, self.db)
        self.zone_of = profile.zone_map()
        self.store = EventStore(self.zone_of)
        self.graph = TemporalGraph(profile.bins, profile.adjacency)
        self._phys, self._posts, self._evs = schedule.phys, schedule.posts, schedule.events
        self._ip = self._iq = self._ie = 0
        self._extra = []
        self._seq = 0
        self.now = 0.0
        self.universe = set(schedule.universe)
        self.model0 = model.copy()
        self.model = model.copy()
        self.samples_X, self.samples_y = [], []
        self.last_obs = {}
        self.observations = []
        self.obs_meta = {}
        self.incidents = H.IncidentBook()
        self.current_hypotheses = []
        self._short_ptr = 0
        self.blocked_extra = set()
        self.solver_log = []
        self.plan_compare = []
        self.proposals = []
        self.recon = ReconciliationService(self.wms, self.db, self._sync_hold)
        self.hyp_hook = None
        self.feat_cache = {}
        self.risk_cache = {}
        self.minutes_today = 0
        self.day = 0
        self._obs_n = 0
        self._demo_n = 0
        risk = cfg["risk"]
        self.window = risk["lookback_days"] * T.MIN_PER_DAY

    # ================================================================== time
    def _next_time(self):
        c = []
        if self._ip < len(self._phys):
            c.append(self._phys[self._ip][0])
        if self._iq < len(self._posts):
            c.append(self._posts[self._iq][0])
        if self._ie < len(self._evs):
            c.append(self._evs[self._ie].ingest_time)
        if self._extra:
            c.append(self._extra[0][0])
        return min(c) if c else None

    def advance_to(self, t: float):
        while True:
            nt = self._next_time()
            if nt is None or nt > t:
                break
            if self._ip < len(self._phys) and self._phys[self._ip][0] == nt:
                _, rec, d = self._phys[self._ip]
                self._truth.apply(rec, d)
                self._ip += 1
            elif self._iq < len(self._posts) and self._posts[self._iq][0] == nt:
                tt, rec, d, ref = self._posts[self._iq]
                self.wms.post(rec, d, tt, ref)
                self._iq += 1
            elif self._ie < len(self._evs) and self._evs[self._ie].ingest_time == nt:
                self._ingest(self._evs[self._ie])
                self._ie += 1
            else:
                _, _, kind, pl = heapq.heappop(self._extra)
                if kind == "phys":
                    self._truth.apply(pl["rec"], pl["delta"])
                elif kind == "post":
                    self.wms.post(pl["rec"], pl["delta"], nt, pl.get("ref"))
                elif kind == "event":
                    self._ingest(pl["event"])
        self.now = max(self.now, t)

    def _ingest(self, e):
        if self.store.ingest(e):
            self.graph.add_event(e)
            for r in e.records():
                self.universe.add(r)

    def _push(self, t, kind, **pl):
        self._seq += 1
        heapq.heappush(self._extra, (float(t), self._seq, kind, pl))

    # ================================================================== access rules
    def accessible(self, bin_id, day=None) -> bool:
        d = self.day if day is None else day
        b = self.profile.bins.get(bin_id)
        if b is None or not b.accessible:
            return False
        if bin_id in self.schedule.blocked.get(d, ()):
            return False
        return bin_id not in self.blocked_extra

    def _sync_hold(self, rec) -> bool:
        return self.store.pending_transfer(rec, self.now, self.cfg["audit"]["sync_hold_minutes"])

    def begin_audit(self, day, compute_risk=True):
        self.day = day
        self.minutes_today = 0
        if compute_risk:
            self.compute_risks()
        else:
            self.feat_cache, self.risk_cache = {}, {}

    # ================================================================== risk
    def features(self, rec):
        x = record_features(self.store, self.wms, self.last_obs, self.zone_of[rec[1]], rec, self.now, self.cfg["risk"])
        if not self.flags["safe_signals"]:
            x[4] = x[5] = 0.0
        return x

    def compute_risks(self, records=None):
        recs = sorted(self.universe) if records is None else list(records)
        if not recs:
            return {}
        X = np.array([self.features(r) for r in recs])
        p = self.model.predict(X)
        self.feat_cache = dict(zip(recs, X))
        self.risk_cache = dict(zip(recs, p.tolist()))
        return self.risk_cache

    def risk_of(self, rec) -> float:
        if rec not in self.risk_cache:
            self.risk_cache[rec] = self.model.score(self.features(rec))
        return self.risk_cache[rec]

    def refit(self, version=None):
        if not self.flags["feedback"] or len(set(self.samples_y)) < 2:
            return False
        self.model = self.model.fit(np.array(self.samples_X), np.array(self.samples_y), prior=self.model0.theta,
                                    lam=self.cfg["risk"]["l2_lambda"], version=version or f"adaptive-d{self.day + 1:02d}")
        return True

    # ================================================================== incidents & hypotheses
    def refresh_incidents(self):
        t = self.now
        risk = self.cfg["risk"]
        thr = risk["open_threshold"]
        new = 0
        shorts = self.store.short_picks
        while self._short_ptr < len(shorts):
            e = shorts[self._short_ptr]
            self._short_ptr += 1
            rec = (e.sku, e.bin)
            inc, is_new = self.incidents.open_or_touch(rec, t, "failed_pick", self.risk_of(rec))
            if is_new:
                new += 1
                self.graph.add_incident(inc)
        for rec, r in self.risk_cache.items():
            if r >= thr:
                inc, is_new = self.incidents.open_or_touch(rec, t, "risk_threshold", r)
                if is_new:
                    new += 1
                    self.graph.add_incident(inc)
        # watchlist: moderately suspicious records also get hypotheses so GIRA can weigh them,
        # but they are not alerts. They drop off again when their score decays (alerts never do).
        floor = risk.get("watch_floor", 1.0)
        for rec, r in self.risk_cache.items():
            if floor <= r < thr and rec not in self.incidents.open:
                inc, is_new = self.incidents.open_or_touch(rec, t, "watchlist", r)
                if is_new:
                    self.graph.add_incident(inc)
        for inc in list(self.incidents.open.values()):
            if inc.reason == "watchlist" and self.risk_of(inc.anchor) < floor:
                self.incidents.close(inc, "DISMISSED", t, "watchlist score dropped below the floor")
        oo = self.store.open_orders_by_sku(t)
        for inc in self.incidents.open.values():
            inc.orders = oo.get(inc.anchor[0], 0)
            inc.risk = max(inc.risk if inc.reason == "failed_pick" else 0.0, self.risk_of(inc.anchor))
        return new

    def build_hypotheses(self):
        risk = self.cfg["risk"]
        incs = sorted(self.incidents.open.values(), key=lambda i: (-(i.risk * i.importance), i.incident_id))
        incs = incs[: risk["max_incidents_planned"]]
        ctx = _Ctx(self)
        best = {}
        for inc in incs:
            ret = self.graph.retrieve(inc.anchor, self.now, self.window, risk["max_hops"])
            hs = H.generate(inc, ret, ctx, use_graph=self.flags["use_graph"])
            inc.hypotheses = hs
            if inc.status == "OPEN":
                inc.status = "AWAITING_INSPECTION"
            if self.hyp_hook:
                self.hyp_hook(inc, hs)
            for h in hs:
                key = (h.kind, tuple(sorted(h.checks)))
                if key not in best or h.value > best[key].value:
                    best[key] = h
        self.current_hypotheses = list(best.values())
        return self.current_hypotheses

    def make_checks(self, hyps, done=frozenset()):
        checks = {}
        for h in hyps:
            for c in h.checks:
                if c in checks:
                    continue
                kind, target = T.parse_check_id(c)
                if kind == "COUNT":
                    checks[c] = Check(c, "COUNT", self.profile.count_cost(target[1]), self.accessible(target[1]), c in done, self.risk_of(target))
                else:
                    checks[c] = Check(c, "REVIEW", int(self.cfg["audit"]["review_cost_minutes"]), True, c in done, 0.0)
        return checks

    def session(self, budget, method="gira", replan=None):
        return InvestigationSession(self, budget, method, self.flags["replan"] if replan is None else replan)

    # ================================================================== physical checks
    def count(self, rec, observed=None, source="simulation", part="baseline", hyp_ids=None, exploration=False):
        """The count service. In simulation it reads the physical truth, in the app a person types it."""
        if observed is None:
            observed = self._truth.count(rec)
            source = "simulation"
        recorded = self.wms.get(rec)
        ver = self.wms.version(rec)
        self._obs_n += 1
        o = T.Observation(f"OBS-{self._obs_n:06d}", rec, int(observed), int(recorded), int(ver), self.now, source, exploration)
        self.observations.append(o)
        self.obs_meta[o.obs_id] = {"part": part, "hyps": set(hyp_ids or ()), "day": self.day, "cost": self.profile.count_cost(rec[1])}
        self.db.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (o.obs_id, rec[0], rec[1], o.observed, o.recorded, o.version, o.time, source, int(exploration), None))
        self.graph.add_observation(o)
        x = self.feat_cache.get(rec)
        if x is None:
            x = self.features(rec)
        self.samples_X.append(np.asarray(x))
        self.samples_y.append(1 if o.diff != 0 else 0)
        self.last_obs[rec] = (self.now, o.diff == 0, ver)
        self.universe.add(rec)
        self.minutes_today += self.profile.count_cost(rec[1])
        return o

    def review(self, ref) -> bool:
        self.minutes_today += int(self.cfg["audit"]["review_cost_minutes"])
        return self._truth.review_ledger(ref)

    def count_list(self, recs, budget, part="baseline", exploration=False, exclude=()):
        """Count records in the given order while they fit in the budget. Returns (observations, minutes)."""
        used, out = 0, []
        skip = set(exclude)
        for r in recs:
            if r in skip or not self.accessible(r[1]):
                continue
            c = self.profile.count_cost(r[1])
            if used + c > budget:
                continue
            out.append(self.count(r, part=part, exploration=exploration))
            skip.add(r)
            used += c
        return out, used

    def countable(self, only_recorded=True):
        recs = self.universe if not only_recorded else [r for r in self.universe if self.wms.get(r) > 0]
        return sorted(r for r in recs if self.accessible(r[1]))

    # ================================================================== reconciliation
    def reconcile(self, observations, links=None, role="supervisor", user="auto-supervisor", auto_approve=True):
        props = self.recon.propose(observations, self.now, links)
        self.proposals.extend(props)
        if auto_approve:
            for p in props:
                if p.status == "PENDING":
                    self.approve(p, role, user)
        self._update_incidents_after(observations, props)
        return props

    def approve(self, p, role, user):
        self.recon.approve(p, role, user, self.now)
        if p.status == "APPLIED":
            for l in p.lines:
                self.last_obs[l["rec"]] = (self.now, True, self.wms.version(l["rec"]))
        return p

    def _update_incidents_after(self, observations, props):
        by_rec = {o.rec: o for o in observations}
        prop_of = {}
        for p in props:
            for r in p.records():
                prop_of[r] = p
        for inc in list(self.incidents.open.values()):
            o = by_rec.get(inc.anchor)
            if o is None:
                continue
            p = prop_of.get(inc.anchor)
            if o.diff == 0:
                self.incidents.close(inc, "FALSE_ALARM", self.now, "anchor counted, record was right")
            elif p is not None and p.status == "APPLIED":
                self.incidents.close(inc, "RESOLVED", self.now, f"reconciled by {p.proposal_id} ({p.kind}, cause: {p.cause})")
            elif p is not None:
                inc.status = "AWAITING_APPROVAL" if p.status == "PENDING" else "BLOCKED"
                inc.log(self.now, f"proposal {p.proposal_id} is {p.status}")

    # ================================================================== demo helpers (app + tests)
    def _demo_id(self, prefix):
        self._demo_n += 1
        return f"DEMO-{prefix}-{self._demo_n:04d}"

    def _register_fault(self, kind, sku, records, **detail):
        f = T.Fault(self._demo_id("FAULT"), kind, self.now, sku, list(records), detail=detail)
        self._truth.add_fault(f)
        self.universe.update(records)
        return f

    def inject_hidden_transfer(self, sku, src, dst, qty, scan_destination=True):
        t = self.now
        q = min(int(qty), self._truth.quantity((sku, src)))
        if q <= 0:
            raise ValueError(f"nothing physically at {sku}@{src} to move")
        ref = self._demo_id("MOV")
        e = T.Event(self._demo_id("EV"), T.TRANSFER_START, sku, t, t + 1, src=src, dst=dst, qty=q, ref=ref, status="STARTED")
        self._push(t + 1, "event", event=e)
        self._push(t + 2, "phys", rec=(sku, src), delta=-q)
        self._push(t + 2, "phys", rec=(sku, dst), delta=q)
        if scan_destination:
            s = T.Event(self._demo_id("SCAN"), T.SCAN, sku, t + 3, t + 4, bin=dst, status="PUTAWAY")
            self._push(t + 4, "event", event=s)
        self._register_fault(T.HIDDEN_TRANSFER, sku, [(sku, src), (sku, dst)], qty=q, ref=ref)
        return ref

    def inject_pick(self, sku, bin_id, qty, lead=30):
        """An order for qty units from bin_id, picked right now. Short if the physical stock isnt there."""
        self.advance_to(self.now)
        t = self.now
        oid = self._demo_id("ORD")
        self._push(t, "event", event=T.Event(self._demo_id("EV"), T.ORDER_CREATED, sku, t - lead, t, bin=bin_id, qty=int(qty), ref=oid, status="OPEN"))
        picked = min(int(qty), self._truth.quantity((sku, bin_id)))
        if picked:
            self._push(t, "phys", rec=(sku, bin_id), delta=-picked)
            self._push(t, "post", rec=(sku, bin_id), delta=-picked, ref=oid)
        st = "OK" if picked == int(qty) else "SHORT"
        self._push(t, "event", event=T.Event(self._demo_id("EV"), T.PICK, sku, t, t, bin=bin_id, qty=picked, requested=int(qty), ref=oid, status=st))
        self.advance_to(t)
        return oid, picked, st

    def inject_duplicate_receipt(self, sku, bin_id, qty):
        t = self.now
        ref = self._demo_id("GRN")
        self._push(t + 1, "phys", rec=(sku, bin_id), delta=int(qty))
        for k in (1, 8):
            self._push(t + k, "post", rec=(sku, bin_id), delta=int(qty), ref=ref)
            self._push(t + k + 1, "event", event=T.Event(self._demo_id("EV"), T.RECEIPT, sku, t + k, t + k + 1, bin=bin_id, qty=int(qty), ref=ref, status="COMPLETED"))
        self._register_fault(T.DUPLICATE_POSTING, sku, [(sku, bin_id)], ref=ref, qty=qty)
        return ref

    def inject_receipt(self, sku, bin_id, qty):
        """A clean receipt (used to show a stale count being rejected)."""
        t = self.now
        ref = self._demo_id("GRN")
        self._push(t, "phys", rec=(sku, bin_id), delta=int(qty))
        self._push(t, "post", rec=(sku, bin_id), delta=int(qty), ref=ref)
        self._push(t, "event", event=T.Event(self._demo_id("EV"), T.RECEIPT, sku, t, t, bin=bin_id, qty=int(qty), ref=ref, status="COMPLETED"))
        self.advance_to(t)
        return ref

    def inject_wrong_bin(self, sku, intended, actual, qty, scan=True):
        t = self.now
        ref = self._demo_id("GRN")
        self._push(t + 1, "phys", rec=(sku, actual), delta=int(qty))
        self._push(t + 1, "post", rec=(sku, intended), delta=int(qty), ref=ref)
        self._push(t + 2, "event", event=T.Event(self._demo_id("EV"), T.RECEIPT, sku, t + 1, t + 2, bin=intended, qty=int(qty), ref=ref, status="COMPLETED"))
        if scan:
            self._push(t + 6, "event", event=T.Event(self._demo_id("SCAN"), T.SCAN, sku, t + 5, t + 6, bin=actual, status="PUTAWAY"))
        self._register_fault(T.WRONG_BIN, sku, [(sku, intended), (sku, actual)], ref=ref, qty=qty)
        return ref

    # evaluator / demo-only peek (the app labels this clearly as ground truth)
    def ground_truth(self, rec) -> int:
        return self._truth.quantity(rec)

    @property
    def truth(self):
        return self._truth


class _Ctx:
    """What hypothesis generation is allowed to see."""

    def __init__(self, eng: Engine):
        self.t = eng.now
        self.wms = eng.wms
        self.store = eng.store
        self.adjacency = eng.profile.adjacency
        self.grace = eng.cfg["risk"]["grace_minutes"]
        self.threshold = eng.cfg["risk"]["open_threshold"]
        self.last_obs = eng.last_obs
        self.risk_of = eng.risk_of
