"""Inspection policies we compare. Same budget (45 min/day), same count service, same costs and
the same reconciliation engine for everyone. Only the choice of what to count differs.

  random         random records that the WMS says hold stock
  round_robin    fixed rotating order over all tracked records
  abc            classic ABC cycle counting by pick volume (A every 7 days, B 14, C 30)
  risk_rank      same risk model as IMMUNEX, but records picked one by one (40 min + 5 explore)
  greedy_bundle  same hypotheses as IMMUNEX, greedy whole bundles (40 min + 5 explore)
  gira           IMMUNEX: CP-SAT joint allocation with replanning (40 min + 5 explore)

The adaptive ones (last three) refit the risk model every day on their own counts.
"""
from __future__ import annotations

import numpy as np


def _explore(eng, minutes, rng, exclude):
    cands = [r for r in eng.countable() if r not in exclude]
    if not cands:
        return [], 0
    order = [cands[i] for i in rng.permutation(len(cands))]
    return eng.count_list(order, minutes, part="exploration", exploration=True)


class Policy:
    name = "base"
    adaptive = False
    flags: dict = {}

    def __init__(self, cfg):
        a = cfg["audit"]
        self.budget = int(a["budget_minutes"])
        self.explore = int(a["exploration_minutes"])

    def audit(self, eng, day, seed):
        raise NotImplementedError


class RandomPolicy(Policy):
    name = "random"

    def audit(self, eng, day, seed):
        rng = np.random.default_rng([seed, day, 5])
        cands = eng.countable()
        order = [cands[i] for i in rng.permutation(len(cands))]
        obs, _ = eng.count_list(order, self.budget)
        eng.reconcile(obs)


class RoundRobinPolicy(Policy):
    name = "round_robin"

    def __init__(self, cfg):
        super().__init__(cfg)
        self.order = None
        self.ptr = 0

    def audit(self, eng, day, seed):
        if self.order is None:
            self.order = sorted(eng.universe, key=lambda r: (r[1], r[0]))
        n = len(self.order)
        used, obs = 0, []
        steps = 0
        while steps < n and used < self.budget:
            r = self.order[self.ptr % n]
            self.ptr += 1
            steps += 1
            if eng.wms.get(r) <= 0 or not eng.accessible(r[1]):
                continue
            c = eng.profile.count_cost(r[1])
            if used + c > self.budget:
                self.ptr -= 1
                break
            obs.append(eng.count(r))
            used += c
        eng.reconcile(obs)


class ABCPolicy(Policy):
    name = "abc"
    INTERVAL = {"A": 7, "B": 14, "C": 30}

    def __init__(self, cfg):
        super().__init__(cfg)
        self.last = {}

    def audit(self, eng, day, seed):
        vol = eng.store.sku_pick_volume
        skus = sorted(vol, key=lambda s: (-vol[s], s))
        n = len(skus)
        cls = {}
        for i, s in enumerate(skus):
            cls[s] = "A" if i < 0.2 * n else ("B" if i < 0.5 * n else "C")
        cands = eng.countable()

        def key(r):
            c = cls.get(r[0], "C")
            due = self.last.get(r, -10**6) + self.INTERVAL[c]
            return (-(day - due), -vol.get(r[0], 0), r)

        cands.sort(key=key)
        obs, _ = eng.count_list(cands, self.budget)
        for o in obs:
            self.last[o.rec] = day
        eng.reconcile(obs)


class RiskRankPolicy(Policy):
    name = "risk_rank"
    adaptive = True

    def audit(self, eng, day, seed):
        risks = eng.risk_cache
        cands = sorted((r for r in eng.countable(only_recorded=False)), key=lambda r: (-risks.get(r, 0.0), r))
        obs, _ = eng.count_list(cands, self.budget - self.explore)
        ex, _ = _explore(eng, self.explore, np.random.default_rng([seed, day, 99]), {o.rec for o in obs})
        eng.reconcile(obs + ex)


class BundlePolicy(Policy):
    adaptive = True

    def __init__(self, cfg, method="gira", name=None, flags=None):
        super().__init__(cfg)
        self.method = method
        self.name = name or ("gira" if method == "gira" else "greedy_bundle")
        self.flags = flags or {}

    def audit(self, eng, day, seed):
        eng.refresh_incidents()
        eng.build_hypotheses()
        main = self.budget - self.explore
        sess = eng.session(main, self.method)
        sess.run()
        done = {o.rec for o in sess.observations}
        left = main - sess.minutes_used
        fill = []
        if left > 0:
            risks = eng.risk_cache
            cands = sorted((r for r in eng.countable(only_recorded=False) if r not in done), key=lambda r: (-risks.get(r, 0.0), r))
            fill, _ = eng.count_list(cands, left, part="fill")
        done |= {o.rec for o in fill}
        ex, _ = _explore(eng, self.explore, np.random.default_rng([seed, day, 99]), done)
        eng.reconcile(sess.observations + fill + ex, links=sess.links())


ABLATIONS = {
    "gira_no_safe": {"safe_signals": False},
    "gira_no_graph": {"use_graph": False},
    "gira_no_feedback": {"feedback": False},
    "gira_no_replan": {"replan": False},
}
MAIN_POLICIES = ["random", "round_robin", "abc", "risk_rank", "greedy_bundle", "gira"]


def make_policy(name, cfg):
    if name == "random":
        return RandomPolicy(cfg)
    if name == "round_robin":
        return RoundRobinPolicy(cfg)
    if name == "abc":
        return ABCPolicy(cfg)
    if name == "risk_rank":
        return RiskRankPolicy(cfg)
    if name == "greedy_bundle":
        return BundlePolicy(cfg, "greedy")
    if name == "gira":
        return BundlePolicy(cfg, "gira")
    if name in ABLATIONS:
        return BundlePolicy(cfg, "gira", name=name, flags=ABLATIONS[name])
    raise KeyError(name)
