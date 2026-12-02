"""Builds one exogenous operation schedule per (profile, scenario, seed).

The important design choice (see docs/PLAN.md, "paired design"): physical execution is decided
here, once, independently of any inspection policy. Every policy then replays exactly the same
schedule. Policies only differ in which records they count and which corrections they post to
their own copy of the WMS. That keeps comparisons fair, at the cost of not modelling how a
corrected WMS would change later order allocation (we disclose that as a limitation).

Three streams come out:
  phys   - (time, record, delta)       physical truth changes (evaluator only)
  posts  - (time, record, delta, ref)  WMS postings, applied to every policy's mock WMS
  events - Event objects               what the planner is allowed to see, by ingest time
plus the fault registry (evaluator only).
"""
from __future__ import annotations

import heapq
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field

import numpy as np

from immunex import types as T
from immunex.simulator.fault_injector import FaultInjector
from immunex.simulator.layout import WarehouseProfile


@dataclass
class Schedule:
    profile_name: str
    seed: int
    initial: dict
    phys: list
    posts: list
    events: list
    faults: list
    blocked: dict
    universe: set
    stats: dict
    config: dict = field(default_factory=dict)

    @property
    def horizon(self) -> float:
        return self.config["simulation"]["days"] * T.MIN_PER_DAY


class ScheduleBuilder:
    def __init__(self, profile: WarehouseProfile, cfg: dict, seed: int):
        self.p = profile
        self.cfg = cfg
        self.seed = seed
        self.rng = np.random.default_rng([seed, 1])
        self.inj = FaultInjector(cfg, np.random.default_rng([seed, 2]))
        self.phys = defaultdict(int, profile.initial)
        self.nom = defaultdict(int, profile.initial)
        self.nom_total = defaultdict(int)
        for (s, _b), q in profile.initial.items():
            self.nom_total[s] += q
        self.sku_bins = defaultdict(set)
        self.bin_skus = defaultdict(set)
        self.rec_list = []
        self._rec_seen = set()
        for rec in profile.initial:
            self._touch(rec)
        self.held = set()
        self.phys_stream, self.post_stream, self.events = [], [], []
        self.heap = []
        self._seq = 0
        self._ids = Counter()
        self.stats = Counter()
        self.recent_skus = deque(maxlen=400)
        self.gaps = defaultdict(list)
        self.blocked = {}
        st = cfg["stress"]
        self.stress = bool(st["enabled"])
        self.missing_frac = float(st["missing_evidence_frac"]) if self.stress else 0.0
        self.frozen = set(cfg.get("frozen_skus", []))     # demo only: keep these out of background ops
        self.mean_order = float((profile.order_qty_values * profile.order_qty_probs).sum())
        self.reorder_point = max(8.0, self.mean_order * 6)

    # -- small helpers -------------------------------------------------------------------------
    def _id(self, prefix):
        self._ids[prefix] += 1
        return f"{prefix}-{self._ids[prefix]:06d}"

    def _touch(self, rec):
        if rec not in self._rec_seen:
            self._rec_seen.add(rec)
            self.rec_list.append(rec)
        self.sku_bins[rec[0]].add(rec[1])
        self.bin_skus[rec[1]].add(rec[0])

    def _phys(self, t, rec, d):
        self.phys[rec] += d
        assert self.phys[rec] >= 0, f"negative physical stock at {rec}"
        self.phys_stream.append((float(t), rec, int(d)))
        self._touch(rec)

    def _post(self, t, rec, d, ref):
        self.nom[rec] += d
        self.nom_total[rec[0]] += d
        self.post_stream.append((float(t), rec, int(d), ref))
        self._touch(rec)

    def _uni(self, lo, hi):
        return float(self.rng.uniform(lo, hi))

    def _int(self, lo, hi):
        return int(self.rng.integers(lo, hi + 1))

    def _in_gap(self, zone, t):
        return any(a <= t <= b for a, b in self.gaps.get(zone, []))

    def _emit(self, kind, sku, t, **kw):
        if kind == T.SCAN and self._in_gap(self.p.zone_of(kw["bin"]), t):
            self.stats["scans_lost_in_feed_gap"] += 1
            return None
        lo, hi = self.cfg["simulation"]["ingest_delay_minutes"]
        ingest = kw.pop("ingest", t + self._uni(lo, hi))
        e = T.Event(self._id({"RECEIPT": "GRNEV", "TRANSFER_START": "MOVEV", "TRANSFER_CONFIRM": "CNF",
                             "ORDER_CREATED": "ORDEV", "PICK": "PCK", "RETURN": "RETEV", "SCAN": "SCAN",
                             "FEED_GAP": "GAP"}[kind]), kind, sku, float(t), float(ingest), **kw)
        self.events.append(e)
        return e

    def _push(self, t, action, **payload):
        self._seq += 1
        heapq.heappush(self.heap, (float(t), self._seq, action, payload))

    def _intent_time(self, day, by_hourly):
        if by_hourly:
            h = int(self.rng.choice(24, p=self.p.hourly))
        else:
            h0, h1 = self.cfg["simulation"]["shift_hours"]
            h = int(self.rng.integers(h0, h1))
        return day * T.MIN_PER_DAY + h * 60 + self._uni(0, 60)

    def _new_bin(self, sku, zone):
        cands = [b for b in self.p.zone_bins[zone] if len(self.bin_skus[b]) < self.p.max_skus_per_bin and b not in self.sku_bins[sku]]
        if not cands:
            return None
        return cands[int(self.rng.integers(len(cands)))]

    # -- operation handlers --------------------------------------------------------------------
    def _do_pick(self, t):
        self.stats["attempted"] += 1
        skus = self.p.skus
        rec = None
        want = int(self.rng.choice(self.p.order_qty_values, p=self.p.order_qty_probs))
        for _ in range(10):
            s = skus[int(self.rng.choice(len(skus), p=self.p.demand))]
            bins = [b for b in self.sku_bins[s] if self.nom[(s, b)] >= 1 and (s, b) not in self.held]
            if bins:
                # allocation rule of the mock WMS: smallest location that covers the line
                # (clears part-full locations first), otherwise the fullest one
                enough = [b for b in bins if self.nom[(s, b)] >= want]
                if enough:
                    b = min(enough, key=lambda x: (self.nom[(s, x)], x))
                else:
                    b = max(bins, key=lambda x: (self.nom[(s, x)], x))
                rec = (s, b)
                break
        fault = self.inj.draw("pick")
        if rec is None:
            self.stats["unexecutable"] += 1
            return
        s, b = rec
        req = int(min(want, self.nom[rec]))
        oid = self._id("ORD")
        lo, hi = self.cfg["simulation"]["order_lead_minutes"]
        self._emit(T.ORDER_CREATED, s, t - self._uni(lo, hi), bin=b, qty=req, ref=oid, status="OPEN")
        picked = min(req, self.phys[rec])
        if picked:
            self._phys(t, rec, -picked)
            self._post(t, rec, -picked, oid)
        status = "OK" if picked == req else "SHORT"
        self._emit(T.PICK, s, t, bin=b, qty=picked, requested=req, ref=oid, status=status)
        if status == "SHORT":
            self.held.add(rec)      # WMS puts the location on hold after a short pick
            self.stats["short_picks"] += 1
        self.stats["picks"] += 1
        self.stats["eligible"] += 1
        self.recent_skus.append(s)
        if fault:
            lo, hi = self.cfg["faults"]["loss_qty"]
            k = min(self._int(lo, hi), self.phys[rec])
            if k > 0:
                self._phys(t + 1, rec, -k)
                self.inj.register(T.SHRINKAGE, t + 1, s, [rec], qty=k)

    def _do_receipt(self, t):
        self.stats["attempted"] += 1
        tot = np.array([self.nom_total[s] for s in self.p.skus], dtype=float)
        w = self.p.demand * np.where(tot < self.reorder_point, 1.0, 0.08)
        s = self.p.skus[int(self.rng.choice(len(w), p=w / w.sum()))]
        q = self._int(*self.p.receipt_qty)
        existing = sorted(b for b in self.sku_bins[s] if (s, b) not in self.held)
        use_existing = bool(existing) and self.rng.random() < 0.75
        b = min(existing, key=lambda x: (self.nom[(s, x)], x)) if use_existing else self._new_bin(s, self.p.sku_zone[s])
        if b is None:
            b = existing[0] if existing else None
        fault = self.inj.draw("receipt")
        if b is None:
            self.stats["unexecutable"] += 1
            return
        rec = (s, b)
        ref = self._id("GRN")
        self.stats["receipts"] += 1
        self.stats["eligible"] += 1
        sc = self.cfg["scans"]
        if fault == T.WRONG_BIN and self.p.adjacency.get(b):
            nbs = self.p.adjacency[b]
            y = nbs[int(self.rng.integers(len(nbs)))]
            self._phys(t, (s, y), q)
            self._post(t, rec, q, ref)
            self._emit(T.RECEIPT, s, t, bin=b, qty=q, ref=ref, status="COMPLETED")
            if self.rng.random() < sc["wrong_bin_prob"]:
                self._push(t + self._uni(5, 60), "scan", sku=s, bin=y)
            self.inj.register(T.WRONG_BIN, t, s, [rec, (s, y)], ref=ref, qty=q, actual_bin=y)
            return
        if fault == T.DUPLICATE_POSTING:
            self._phys(t, rec, q)
            self._post(t, rec, q, ref)
            self._emit(T.RECEIPT, s, t, bin=b, qty=q, ref=ref, status="COMPLETED")
            self._push(t + self._uni(1, 20), "dup_post", sku=s, bin=b, qty=q, ref=ref)
            self.inj.register(T.DUPLICATE_POSTING, t, s, [rec], ref=ref, qty=q)
            return
        if fault == T.MISSED_RECEIPT:
            self._phys(t, rec, q)
            self.inj.register(T.MISSED_RECEIPT, t, s, [rec], ref=ref, qty=q)
            return
        self._phys(t, rec, q)
        self._post(t, rec, q, ref)
        self._emit(T.RECEIPT, s, t, bin=b, qty=q, ref=ref, status="COMPLETED")
        if self.rng.random() < sc["putaway_prob"]:
            self._push(t + self._uni(1, 10), "scan", sku=s, bin=b)

    def _do_transfer(self, t):
        self.stats["attempted"] += 1
        src = None
        n = len(self.rec_list)
        for _ in range(40):
            rec = self.rec_list[int(self.rng.integers(n))]
            if self.phys[rec] >= 2 and self.nom[rec] >= 2 and rec[0] not in self.frozen:
                src = rec
                break
        fault = self.inj.draw("transfer")
        withhold = self.rng.random() < self.missing_frac
        if src is None:
            self.stats["unexecutable"] += 1
            return
        s, sb = src
        zone = self.p.zone_of(sb)
        others = sorted(b for b in self.sku_bins[s] if b != sb and self.p.zone_of(b) == zone)
        if others and self.rng.random() < 0.5:
            db = others[int(self.rng.integers(len(others)))]
        else:
            db = self._new_bin(s, zone)
            if db is None or db == sb:
                db = others[0] if others else None
        if db is None:
            self.stats["unexecutable"] += 1
            return
        dst = (s, db)
        q = self._int(1, max(1, min(self.phys[src], self.nom[src]) // 2))
        mid = self._id("MOV")
        self.stats["transfers"] += 1
        self.stats["eligible"] += 1
        if withhold:
            self.stats["withheld_transfer_evidence"] += 1
        self._emit(T.TRANSFER_START, s, t, src=sb, dst=None if withhold else db, qty=q, ref=mid, status="STARTED")
        clo, chi = self.cfg["simulation"]["confirm_delay_minutes"]
        if fault == T.HIDDEN_TRANSFER:
            self._phys(t, src, -q)
            self._phys(t, dst, q)
            if self.rng.random() < self.cfg["scans"]["hidden_transfer_dest_prob"]:
                self._push(t + self._uni(1, 15), "scan", sku=s, bin=db)
            self.inj.register(T.HIDDEN_TRANSFER, t, s, [src, dst], ref=mid, qty=q, dest_withheld=withhold)
            return
        if fault == T.PARTIAL_TRANSFER:
            k = self._int(1, max(1, q // 3))
            qp = q + k if self.rng.random() < 0.5 else q - k
            if 1 <= qp <= self.phys[src] and qp != q:
                self._phys(t, src, -qp)
                self._phys(t, dst, qp)
                self._push(t + self._uni(clo, chi), "confirm", sku=s, src=sb, dst=db, qty=q, ref=mid, withhold=withhold)
                self.inj.register(T.PARTIAL_TRANSFER, t, s, [src, dst], ref=mid, qty=q, physical_qty=qp)
                return
            fault = None
        self._phys(t, src, -q)
        self._phys(t, dst, q)
        if fault == T.DELAYED_CONFIRMATION:
            dlo, dhi = self.cfg["faults"]["delayed_confirm_minutes"]
            tc = t + self._uni(dlo, dhi)
            self._push(tc, "confirm", sku=s, src=sb, dst=db, qty=q, ref=mid, withhold=withhold)
            self.inj.register(T.DELAYED_CONFIRMATION, t, s, [src, dst], transient=True, resolve_time=tc, ref=mid, qty=q)
            return
        self._push(t + self._uni(clo, chi), "confirm", sku=s, src=sb, dst=db, qty=q, ref=mid, withhold=withhold)

    def _do_return(self, t):
        self.stats["attempted"] += 1
        if self.recent_skus:
            s = self.recent_skus[int(self.rng.integers(len(self.recent_skus)))]
            if s in self.frozen:
                s = self.recent_skus[0]
        else:
            s = self.p.skus[int(self.rng.choice(len(self.p.skus), p=self.p.demand))]
        existing = sorted(b for b in self.sku_bins[s] if self.nom[(s, b)] > 0)
        fault = self.inj.draw("return")
        if not existing:
            self.stats["unexecutable"] += 1
            return
        b = existing[int(self.rng.integers(len(existing)))]
        rec = (s, b)
        q = self._int(*self.p.return_qty)
        ref = self._id("RET")
        self.stats["returns"] += 1
        self.stats["eligible"] += 1
        if fault == T.RETURN_MISPLACED and self.p.adjacency.get(b):
            nbs = self.p.adjacency[b]
            y = nbs[int(self.rng.integers(len(nbs)))]
            self._phys(t, (s, y), q)
            self._post(t, rec, q, ref)
            self._emit(T.RETURN, s, t, bin=b, qty=q, ref=ref, status="COMPLETED")
            if self.rng.random() < self.cfg["scans"]["return_prob"]:
                self._push(t + self._uni(2, 30), "scan", sku=s, bin=y)
            self.inj.register(T.RETURN_MISPLACED, t, s, [rec, (s, y)], ref=ref, qty=q, actual_bin=y)
            return
        self._phys(t, rec, q)
        self._post(t, rec, q, ref)
        self._emit(T.RETURN, s, t, bin=b, qty=q, ref=ref, status="COMPLETED")

    def _do_scan_ok(self, t):
        for _ in range(20):
            rec = self.rec_list[int(self.rng.integers(len(self.rec_list)))]
            if self.phys[rec] > 0 and rec[0] not in self.frozen:
                self._emit(T.SCAN, rec[0], t, bin=rec[1], status="ROUTINE")
                return

    def _do_scan_err(self, t):
        bins = list(self.p.bins)
        for _ in range(20):
            s = self.p.skus[int(self.rng.integers(len(self.p.skus)))]
            b = bins[int(self.rng.integers(len(bins)))]
            if self.phys[(s, b)] == 0 and self.nom[(s, b)] == 0 and s not in self.frozen:
                self._emit(T.SCAN, s, t, bin=b, status="ROUTINE")
                self.stats["scan_errors"] += 1
                return

    def _handle(self, t, action, pl):
        if action == "pick":
            self._do_pick(t)
        elif action == "receipt":
            self._do_receipt(t)
        elif action == "transfer":
            self._do_transfer(t)
        elif action == "return":
            self._do_return(t)
        elif action == "scan_ok":
            self._do_scan_ok(t)
        elif action == "scan_err":
            self._do_scan_err(t)
        elif action == "scan":
            self._emit(T.SCAN, pl["sku"], t, bin=pl["bin"], status="PUTAWAY")
        elif action == "confirm":
            s = pl["sku"]
            self._post(t, (s, pl["src"]), -pl["qty"], pl["ref"])
            self._post(t, (s, pl["dst"]), pl["qty"], pl["ref"])
            if not pl["withhold"]:
                self._emit(T.TRANSFER_CONFIRM, s, t, src=pl["src"], dst=pl["dst"], qty=pl["qty"], ref=pl["ref"], status="CONFIRMED")
        elif action == "dup_post":
            s, b = pl["sku"], pl["bin"]
            self._post(t, (s, b), pl["qty"], pl["ref"])
            self._emit(T.RECEIPT, s, t, bin=b, qty=pl["qty"], ref=pl["ref"], status="COMPLETED")

    # -- main loop -----------------------------------------------------------------------------
    def build(self) -> Schedule:
        sim = self.cfg["simulation"]
        st = self.cfg["stress"]
        sc = self.cfg["scans"]
        days = sim["days"]
        zones = sorted(self.p.zone_bins)
        accessible = sorted(b for b, v in self.p.bins.items() if v.accessible)
        for day in range(days):
            peak = self.stress and st["peak_days"][0] <= day <= st["peak_days"][1]
            if peak and st["blocked_frac"] > 0:
                k = int(round(len(accessible) * st["blocked_frac"]))
                self.blocked[day] = set(self.rng.choice(accessible, size=k, replace=False).tolist())
            if self.stress and st["feed_gap_prob"] > 0:
                h0, h1 = sim["shift_hours"]
                for z in zones:
                    if self.rng.random() < st["feed_gap_prob"]:
                        a = day * T.MIN_PER_DAY + self._uni(h0 * 60, (h1 - 3) * 60)
                        b = a + self._uni(60, 180)
                        self.gaps[z].append((a, b))
                        self._emit(T.FEED_GAP, "", a, zone=z, end_time=b, ingest=b, status="GAP")
            for op, base in sim["ops_per_day"].items():
                lam = base * (st["peak_multiplier"] if (peak and op == "pick") else 1.0)
                for _ in range(int(self.rng.poisson(lam))):
                    self._push(self._intent_time(day, op == "pick"), op)
            for _ in range(int(self.rng.poisson(sc["ok_per_day"]))):
                self._push(self._intent_time(day, False), "scan_ok")
            for _ in range(int(self.rng.poisson(sc["error_per_day"]))):
                self._push(self._intent_time(day, False), "scan_err")
            day_end = (day + 1) * T.MIN_PER_DAY
            while self.heap and self.heap[0][0] < day_end:
                t, _, action, pl = heapq.heappop(self.heap)
                self._handle(t, action, pl)
        while self.heap:
            t, _, action, pl = heapq.heappop(self.heap)
            self._handle(t, action, pl)

        self.events.sort(key=lambda e: (e.ingest_time, e.event_time, e.event_id))
        self.phys_stream.sort(key=lambda x: x[0])
        self.post_stream.sort(key=lambda x: x[0])
        universe = set(self.p.initial) | {r for _, r, _ in self.phys_stream} | {r for _, r, _, _ in self.post_stream}
        faults = sorted(self.inj.registry, key=lambda f: f.time)
        stats = dict(self.stats)
        stats["injected_faults"] = len(faults)
        stats["persistent_faults"] = sum(1 for f in faults if not f.transient)
        stats["transient_faults"] = sum(1 for f in faults if f.transient)
        for f in faults:
            stats[f"fault_{f.kind}"] = stats.get(f"fault_{f.kind}", 0) + 1
        return Schedule(self.p.name, self.seed, dict(self.p.initial), self.phys_stream, self.post_stream,
                        self.events, faults, self.blocked, universe, stats, self.cfg)


def build_schedule(profile: WarehouseProfile, cfg: dict, seed: int) -> Schedule:
    return ScheduleBuilder(profile, cfg, seed).build()
