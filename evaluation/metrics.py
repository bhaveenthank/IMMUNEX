"""Evaluator. This side IS allowed to look at physical truth, that is the whole point of it.

KPIs (definitions match docs/PLAN.md and the report):
  1. location_iri     % of the fixed tracked set U where WMS qty != physical qty
                      (mean over the 30 end-of-day snapshots, U includes zero-qty destinations)
  2. resolved_per_audit_hour   verified fault episodes resolved / audit hours actually used
  3. median_resolution_hours   fault time -> reconciliation, resolved episodes only
                               (unresolved share reported next to it, they are censored)
  4. unnecessary_check_rate    counts that found the record correct AND did not share a
                               hypothesis with a count that found a discrepancy that day

Fault episodes: persistent faults touching overlapping records are merged into one episode, so
one correction can never be counted as several resolved incidents. Transient faults (delayed
confirmations that sync on their own) are not episodes. An episode is resolved when all its
records agree with physical stock again AND at least one of them got a correction after the
episode started. If they agree with no correction (things cancelled out), it is closed as
"self_cancelled" and not credited to anyone.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from immunex import types as T


class Evaluator:
    def __init__(self, eng):
        self.eng = eng
        self.truth = eng.truth
        self.wms = eng.wms
        self.U = sorted(eng.schedule.universe)
        self.faults = sorted(eng.schedule.faults, key=lambda f: f.time)
        self._fp = 0
        self.episodes = {}
        self.rec_ep = {}
        self._n = 0
        self.daily = []
        self.transient = 0
        self.minutes_total = 0
        self.hyp_recall = {}
        self.incorrect_adjustments = 0
        self._applied_seen = 0
        eng.hyp_hook = self.on_hyps

    def sync_faults(self, t):
        while self._fp < len(self.faults) and self.faults[self._fp].time <= t:
            f = self.faults[self._fp]
            self._fp += 1
            if f.transient:
                self.transient += 1
                continue
            recs = set(map(tuple, f.records))
            hit = sorted({self.rec_ep[r] for r in recs if r in self.rec_ep})
            if hit:
                eid = hit[0]
                ep = self.episodes[eid]
                for other in hit[1:]:
                    o = self.episodes.pop(other)
                    ep["records"] |= o["records"]
                    ep["kinds"] += o["kinds"]
                    ep["start"] = min(ep["start"], o["start"])
                    ep["n_faults"] += o["n_faults"]
                ep["records"] |= recs
                ep["kinds"].append(f.kind)
                ep["n_faults"] += 1
            else:
                self._n += 1
                eid = self._n
                self.episodes[eid] = {"id": eid, "records": set(recs), "start": f.time, "kinds": [f.kind],
                                      "n_faults": 1, "status": "open", "resolved_at": None}
            for r in self.episodes[eid]["records"]:
                self.rec_ep[r] = eid

    def after_audit(self, t):
        self.minutes_total += self.eng.minutes_today
        props = [p for p in self.eng.proposals if p.status == "APPLIED"]
        for p in props[self._applied_seen:]:
            for r in p.records():
                if self.truth.quantity(r) != self.wms.get(r):
                    self.incorrect_adjustments += 1
        self._applied_seen = len(props)
        for eid, ep in list(self.episodes.items()):
            if ep["status"] != "open":
                continue
            if all(self.truth.quantity(r) == self.wms.get(r) for r in ep["records"]):
                fixed = any(self.wms.last_correction.get(r, -1.0) >= ep["start"] for r in ep["records"])
                ep["status"] = "resolved" if fixed else "self_cancelled"
                ep["resolved_at"] = t
                for r in ep["records"]:
                    if self.rec_ep.get(r) == eid:
                        del self.rec_ep[r]

    def iri(self) -> float:
        bad = sum(1 for r in self.U if self.truth.quantity(r) != self.wms.get(r))
        return 100.0 * bad / max(1, len(self.U))

    def snapshot(self, day):
        self.daily.append({"day": day + 1, "location_iri": self.iri(),
                           "open_episodes": sum(1 for e in self.episodes.values() if e["status"] == "open"),
                           "resolved_cum": sum(1 for e in self.episodes.values() if e["status"] == "resolved"),
                           "audit_minutes": self.eng.minutes_today})

    def on_hyps(self, inc, hyps):
        eid = self.rec_ep.get(inc.anchor)
        if eid is None or eid in self.hyp_recall:
            return
        need = self.episodes[eid]["records"]
        top = sorted([h for h in hyps if h.testable], key=lambda h: -h.q)[:3]
        hit = False
        for h in top:
            recs = {T.parse_check_id(c)[1] for c in h.checks if c.startswith("COUNT:")}
            if need <= recs:
                hit = True
        self.hyp_recall[eid] = hit

    def _plan_compare(self) -> dict:
        pc = [p for p in self.eng.plan_compare if p["greedy"] > 0 or p["gira"] > 0]
        if not pc:
            return {"plan_instances": 0, "plan_gira_beats_greedy_share": float("nan"), "plan_gain_vs_greedy_pct": float("nan"),
                    "plan_gain_vs_risk_rank_pct": float("nan")}
        g = np.array([p["gira"] for p in pc])
        gr = np.array([p["greedy"] for p in pc])
        rr = np.array([p["risk_rank"] for p in pc])
        return {"plan_instances": len(pc), "plan_gira_beats_greedy_share": float(np.mean(g > gr + 1e-9)),
                "plan_gain_vs_greedy_pct": float(100 * (g.sum() - gr.sum()) / gr.sum()) if gr.sum() > 0 else float("nan"),
                "plan_gain_vs_risk_rank_pct": float(100 * (g.sum() - rr.sum()) / rr.sum()) if rr.sum() > 0 else float("nan")}

    def summary(self) -> dict:
        eps = list(self.episodes.values())
        resolved = [e for e in eps if e["status"] == "resolved"]
        unresolved = [e for e in eps if e["status"] == "open"]
        times = [(e["resolved_at"] - e["start"]) / 60.0 for e in resolved]
        obs = self.eng.observations
        meta = self.eng.obs_meta
        bad_hyps_by_day = defaultdict(set)
        for o in obs:
            if o.diff != 0:
                bad_hyps_by_day[meta[o.obs_id]["day"]] |= meta[o.obs_id]["hyps"]
        correct = informative = 0
        expl = expl_hits = 0
        for o in obs:
            m = meta[o.obs_id]
            if m["part"] == "exploration":
                expl += 1
                expl_hits += int(o.diff != 0)
            if o.diff == 0:
                correct += 1
                if m["hyps"] & bad_hyps_by_day[m["day"]]:
                    informative += 1
        n = len(obs)
        unnecessary = correct - informative
        hours = self.minutes_total / 60.0
        solver = self.eng.solver_log
        gira_runs = [s for s in solver if s[0] == "gira"]
        iri_series = [d["location_iri"] for d in self.daily]
        db = self.eng.db
        unauthorized = db.query("SELECT COUNT(*) FROM corrections WHERE role NOT IN ('supervisor','admin')")[0][0]
        recall = list(self.hyp_recall.values())
        return {
            "persistent_episodes": len(eps),
            "resolved_episodes": len(resolved),
            "unresolved_episodes": len(unresolved),
            "self_cancelled_episodes": sum(1 for e in eps if e["status"] == "self_cancelled"),
            "transient_faults": self.transient,
            "inspection_count": n,
            "inspection_minutes": self.minutes_total,
            "discrepancies_found": sum(1 for o in obs if o.diff != 0),
            "correct_checks": correct,
            "correct_informative_checks": informative,
            "unnecessary_checks": unnecessary,
            "exploration_checks": expl,
            "exploration_hits": expl_hits,
            "location_iri": float(np.mean(iri_series)) if iri_series else float("nan"),
            "final_iri": iri_series[-1] if iri_series else float("nan"),
            "resolution_efficiency": len(resolved) / hours if hours > 0 else 0.0,
            "median_resolution_hours": float(np.median(times)) if times else float("nan"),
            "unresolved_fraction": len(unresolved) / len(eps) if eps else 0.0,
            "unnecessary_check_rate": 100.0 * unnecessary / n if n else 0.0,
            "corrections_applied": self.eng.recon.applied,
            "corrections_held": sum(1 for p in self.eng.proposals if p.status == "HELD"),
            "stale_rejections": self.eng.recon.rejected_stale,
            "incorrect_adjustments": self.incorrect_adjustments,
            "unauthorized_adjustments": int(unauthorized),
            "opened_incidents": sum(1 for i in self.eng.incidents.all.values() if i.reason != "watchlist"),
            "watchlist_entries": sum(1 for i in self.eng.incidents.all.values() if i.reason == "watchlist"),
            "top3_hypothesis_recall": float(np.mean(recall)) if recall else float("nan"),
            "top3_recall_n": len(recall),
            "solver_calls": len(gira_runs),
            "solver_runtime_mean_s": float(np.mean([s[2] for s in gira_runs])) if gira_runs else 0.0,
            "solver_runtime_max_s": float(np.max([s[2] for s in gira_runs])) if gira_runs else 0.0,
            "solver_optimal_share": float(np.mean([s[1] == "OPTIMAL" for s in gira_runs if s[1] != "EMPTY"])) if [s for s in gira_runs if s[1] != "EMPTY"] else float("nan"),
            "solver_fallbacks": sum(1 for s in gira_runs if str(s[1]).startswith("FALLBACK")),
            "model_version": self.eng.model.version,
            **self._plan_compare(),
        }
