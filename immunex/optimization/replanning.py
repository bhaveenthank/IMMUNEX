"""One investigation session: plan -> do one check -> update evidence -> replan.

After each check:
  * the minutes are taken off the remaining budget
  * every hypothesis that needed this check gets supported or contradicted
    (a count with no difference where we expected one contradicts it)
  * contradicted hypotheses leave the plan, the incident gets rescored
  * already done checks stay in with cost 0 (their stock version is still valid, the session
    happens at one point in sim time so nothing can move in between)
  * then GIRA (or greedy) runs again on what is left
"""
from __future__ import annotations

from collections import defaultdict

from immunex import types as T
from immunex.intelligence import hypotheses as H
from immunex.optimization import exhaustive, gira, greedy, risk_ranking


def _sign(x):
    return (x > 0) - (x < 0)


class InvestigationSession:
    def __init__(self, eng, budget: int, method: str = "gira", replan: bool = True):
        self.eng = eng
        self.budget = int(budget)
        self.remaining = int(budget)
        self.method = method
        self.replan = replan
        self.hyps = list(eng.current_hypotheses)
        self.by_inc = defaultdict(list)
        for h in self.hyps:
            self.by_inc[h.incident_id].append(h)
        self.done = {}
        self.order = []
        self.plans = []
        self.minutes_used = 0
        self.observations = []
        self.events_log = []

    # -- planning -------------------------------------------------------------------------------
    def active(self):
        return [h for h in self.hyps if h.status != "CONTRADICTED"]

    def checks(self):
        return self.eng.make_checks(self.active(), done=set(self.done))

    def plan(self):
        checks = self.checks()
        act = self.active()
        tl = self.eng.cfg["gira"]["time_limit_s"]
        if self.method == "gira":
            res = gira.solve(checks, act, self.remaining, time_limit=tl, scale=self.eng.cfg["gira"]["weight_scale"])
        elif self.method == "greedy":
            res = greedy.solve(checks, act, self.remaining)
        elif self.method == "exhaustive":
            res = exhaustive.solve(checks, act, self.remaining)
        else:
            res = risk_ranking.solve(checks, act, self.remaining)
        if self.method == "gira" and not self.plans and getattr(self.eng, "plan_compare", None) is not None:
            # same instance, three planners -> lets us measure what joint optimisation buys
            g = greedy.solve(checks, act, self.remaining)
            r = risk_ranking.solve(checks, act, self.remaining)
            self.eng.plan_compare.append({"day": self.eng.day, "n_checks": len(checks), "n_hyps": len([h for h in act if h.testable]),
                                          "budget": self.remaining, "gira": res.objective, "greedy": g.objective,
                                          "risk_rank": r.objective, "gira_status": res.status, "gira_runtime_s": res.runtime_s})
        self.plans.append(res)
        self.eng.solver_log.append((res.method, res.status, res.runtime_s, len(checks), len(act)))
        return res, checks

    def next_check(self, res, checks):
        todo = [c for c in res.selected if c not in self.done]
        if not todo:
            return None
        cov = set(res.covered)
        val = defaultdict(float)
        for h in self.active():
            if h.hyp_id in cov:
                for c in h.checks:
                    val[c] += h.value
        # biggest stake first, cheaper first on ties; anchors tend to come first which is what
        # we want because they can kill a hypothesis early
        todo.sort(key=lambda c: (-val[c], checks[c].cost, c))
        return todo[0]

    # -- doing ----------------------------------------------------------------------------------
    def cost_of(self, check_id):
        kind, target = T.parse_check_id(check_id)
        if kind == "COUNT":
            return self.eng.profile.count_cost(target[1])
        return int(self.eng.cfg["audit"]["review_cost_minutes"])

    def execute(self, check_id, observed=None, source="simulation"):
        kind, target = T.parse_check_id(check_id)
        cost = self.cost_of(check_id)
        if check_id in self.done:
            return self.done[check_id]
        if kind == "COUNT":
            if not self.eng.accessible(target[1]):
                raise ValueError(f"{target[1]} is not accessible right now")
            res = self.eng.count(target, observed=observed, source=source, part="bundle", hyp_ids=self._hyp_ids(check_id))
            self.observations.append(res)
        else:
            res = self.eng.review(target)
        self.remaining -= cost
        self.minutes_used += cost
        self.done[check_id] = res
        self.order.append(check_id)
        self.update_evidence(check_id, res)
        return res

    def _hyp_ids(self, check_id):
        return {h.hyp_id for h in self.hyps if check_id in h.checks}

    def update_evidence(self, check_id, res):
        touched = set()
        for h in self.active():
            if check_id not in h.checks:
                continue
            e = h.expect.get(check_id, 0)
            if e == H.REVIEW_EXPECT:
                ok = bool(res)
            else:
                d = res.diff
                ok = (d != 0) if e == 0 else (d != 0 and _sign(d) == e)
            if ok:
                h.support_types.add(f"verified:{check_id}")
                h.status = "SUPPORTED"
            else:
                h.contradict_types.add(f"contradicted_by:{check_id}")
                h.status = "CONTRADICTED"
                self.events_log.append((self.eng.now, f"{h.hyp_id} ({h.kind}) contradicted by {check_id}"))
            if h.status != "CONTRADICTED" and all(c in self.done for c in h.checks):
                h.status = "CONFIRMED"
            touched.add(h.incident_id)
        for inc_id in touched:
            inc = self.eng.incidents.all[inc_id]
            hs = self.by_inc[inc_id]
            H.score(hs, inc.r_plan, inc.importance)
            for h in hs:
                if h.status == "CONTRADICTED":
                    h.value = 0.0

    def report_inaccessible(self, bin_id):
        self.eng.blocked_extra.add(bin_id)
        self.events_log.append((self.eng.now, f"{bin_id} reported inaccessible, replanning without it"))

    def run(self, max_steps: int = 500):
        if not self.replan:
            res, checks = self.plan()
            for c in sorted([c for c in res.selected if c not in self.done], key=lambda c: (checks[c].cost, c)):
                if self.cost_of(c) <= self.remaining:
                    self.execute(c)
            return self
        for _ in range(max_steps):
            res, checks = self.plan()
            c = self.next_check(res, checks)
            if c is None or self.cost_of(c) > self.remaining:
                break
            self.execute(c)
        return self

    def links(self):
        """rec -> (incident_id, hypotheses) for reconciliation."""
        out = {}
        for h in self.hyps:
            for c in h.checks:
                if c.startswith("COUNT:"):
                    rec = T.parse_check_id(c)[1]
                    inc_id, lst = out.get(rec, (h.incident_id, []))
                    lst.append(h)
                    out[rec] = (inc_id, lst)
        return out
