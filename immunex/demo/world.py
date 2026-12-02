"""Demo world for the web app. One per browser session, so two reviewers never share state.

It is the normal Engine running a normal generated schedule (background warehouse traffic),
plus one "story" SKU (P001, A12 = 60, B08 = 20) that background traffic never touches, so the
hidden transfer demo from our proposal can be replayed cleanly on top of a busy warehouse.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from evaluation.baselines import BundlePolicy
from evaluation.benchmark import load_models
from immunex import types as T
from immunex.config import load_config
from immunex.engine import Engine
from immunex.simulator.event_generator import Schedule, build_schedule
from immunex.simulator.layout import footwear_profile, synthetic_profile

STORY_SKU = "P001"


def _story_profile(cfg, seed):
    p = synthetic_profile(cfg, seed)
    p.initial = {r: q for r, q in p.initial.items() if r[0] != STORY_SKU}
    p.initial[(STORY_SKU, "A12")] = 60
    p.initial[(STORY_SKU, "B08")] = 20
    d = p.demand.copy()
    d[p.sku_index[STORY_SKU]] = 0.0
    p.demand = d / d.sum()
    p.sku_names[STORY_SKU] = "USB cable (demo item)"
    return p


class DemoWorld:
    def __init__(self, dataset: str = "synthetic", seed: int = 42, warmup_days: int = 2):
        self.dataset = dataset
        self.seed = seed
        self.manual_only = False
        names = ["normal"] if dataset == "synthetic" else ["footwear", "normal"]
        self.cfg = load_config(*names, overrides={"frozen_skus": [STORY_SKU]} if dataset == "synthetic" else None)
        self.profile = _story_profile(self.cfg, seed) if dataset == "synthetic" else footwear_profile(self.cfg, seed)
        self.schedule = build_schedule(self.profile, self.cfg, seed)
        full, _ = load_models()
        self.eng = Engine(self.profile, self.schedule, self.cfg, full)
        self.log = []
        self.session = None
        self.last_plan = None
        self.pending = []
        self._warmup(warmup_days)
        self.analyse()

    @classmethod
    def from_import(cls, profile, events, cfg=None):
        """World built from user CSVs: WMS state from postings implied by events, counts must be typed in."""
        self = cls.__new__(cls)
        self.dataset, self.seed, self.manual_only = "imported", 0, True
        self.cfg = cfg or load_config("normal")
        self.profile = profile
        posts = []
        for e in events:
            if e.kind in (T.RECEIPT, T.RETURN):
                posts.append((e.event_time, (e.sku, e.bin), e.qty, e.ref))
            elif e.kind == T.PICK:
                posts.append((e.event_time, (e.sku, e.bin), -e.qty, e.ref))
            elif e.kind == T.TRANSFER_CONFIRM and e.src and e.dst:
                posts += [(e.event_time, (e.sku, e.src), -e.qty, e.ref), (e.event_time, (e.sku, e.dst), e.qty, e.ref)]
        posts.sort(key=lambda x: x[0])
        events = sorted(events, key=lambda e: (e.ingest_time, e.event_time))
        uni = set(profile.initial) | {p[1] for p in posts}
        sched = Schedule("imported", 0, dict(profile.initial), [(t, r, d) for t, r, d, _ in posts], posts, events, [], {}, uni, {}, self.cfg)
        full, _ = load_models()
        self.schedule = sched
        self.eng = Engine(profile, sched, self.cfg, full)
        self.log, self.session, self.last_plan, self.pending = [], None, None, []
        end = max([e.ingest_time for e in events] + [0.0])
        self.eng.advance_to(end + 1)
        self.analyse()
        return self

    # ------------------------------------------------------------------ time
    def _warmup(self, days):
        """Let IMMUNEX run a few normal days on its own so the demo starts with some history."""
        hour = self.cfg["audit"]["hour"]
        pol = BundlePolicy(self.cfg, "gira")
        for d in range(days):
            self.eng.advance_to(d * T.MIN_PER_DAY + hour * 60)
            self.eng.begin_audit(d)
            pol.audit(self.eng, d, self.seed)
            self.eng.refit(version=f"demo-d{d + 1:02d}")
        self.eng.advance_to(days * T.MIN_PER_DAY + 9 * 60)
        self.note(f"warm-up: IMMUNEX ran {days} normal day(s) on its own")

    @property
    def now(self):
        return self.eng.now

    @property
    def day(self):
        return int(self.eng.now // T.MIN_PER_DAY)

    def note(self, msg):
        self.log.append((self.eng.now, msg))

    def advance(self, minutes):
        self.eng.advance_to(self.eng.now + minutes)
        self.note(f"clock moved forward {minutes / 60:g} h")
        self.analyse()

    def analyse(self):
        """Risk + incidents + hypotheses as of now (what the controller sees)."""
        self.eng.day = self.day
        self.eng.compute_risks()
        self.eng.refresh_incidents()
        self.eng.build_hypotheses()

    def auto_day(self):
        """Jump to the next audit time and let GIRA run the audit with auto approval."""
        hour = self.cfg["audit"]["hour"]
        target = self.day * T.MIN_PER_DAY + hour * 60
        if self.eng.now >= target:
            target += T.MIN_PER_DAY
        self.eng.advance_to(target)
        d = self.day
        self.eng.begin_audit(d)
        before = self.eng.recon.applied
        BundlePolicy(self.cfg, "gira").audit(self.eng, d, self.seed)
        self.eng.refit(version=f"demo-d{d + 1:02d}")
        self.note(f"auto audit on day {d + 1}: {self.eng.recon.applied - before} correction(s) applied")
        self.analyse()

    # ------------------------------------------------------------------ helpers for pages
    def risk_table(self):
        rows = []
        for rec, r in self.eng.risk_cache.items():
            x = self.eng.feat_cache.get(rec)
            if x is None:
                continue
            rows.append({"sku": rec[0], "bin": rec[1], "zone": self.profile.zone_of(rec[1]), "risk": r,
                         "wms_qty": self.eng.wms.get(rec), "failed_pick": x[0], "overdue_transfer": x[1], "duplicate_event": x[2],
                         "incompatible_scan": x[3], "verified_count": x[4], "completed_movement": x[5], "missing_data": x[6]})
        rows.sort(key=lambda r: -r["risk"])
        return rows

    def bin_risk(self):
        out = defaultdict(float)
        for rec, r in self.eng.risk_cache.items():
            out[rec[1]] = max(out[rec[1]], r)
        return out

    def truth_vs_wms(self, records):
        return [{"sku": r[0], "bin": r[1], "wms": self.eng.wms.get(r), "physical (evaluator only)": self.eng.ground_truth(r),
                 "match": self.eng.wms.get(r) == self.eng.ground_truth(r)} for r in records]

    def iri(self):
        U = sorted(self.eng.universe)
        bad = sum(1 for r in U if self.eng.wms.get(r) != self.eng.ground_truth(r))
        return 100.0 * bad / max(1, len(U)), bad, len(U)

    def np_seed(self):
        return np.random.default_rng([self.seed, self.day, 7])
