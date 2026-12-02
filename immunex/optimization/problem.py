"""Shared planning data types: physical checks (hypergraph vertices) and the plan result."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Check:
    check_id: str
    kind: str                 # COUNT | REVIEW
    cost: int                 # minutes
    accessible: bool = True
    done: bool = False        # already done this session with a still valid stock version
    risk: float = 0.0


@dataclass
class PlanResult:
    selected: list
    covered: list
    objective: float
    cost: int
    status: str
    runtime_s: float
    method: str
    budget: int
    scale: int = 1000
    notes: list = field(default_factory=list)


def bundle_items(hyps, checks):
    """Only testable hypotheses whose checks we know about."""
    return [h for h in hyps if h.testable and h.value > 0 and all(c in checks for c in h.checks)]


def covered_by(selected: set, hyps, checks) -> list:
    out = []
    for h in hyps:
        if all(c in selected and checks[c].accessible for c in h.checks):
            out.append(h.hyp_id)
    return out


def plan_value(selected: set, hyps, checks) -> float:
    cov = set(covered_by(selected, hyps, checks))
    return float(sum(h.value for h in hyps if h.hyp_id in cov))


def plan_cost(selected: set, checks) -> int:
    return int(sum(checks[c].cost for c in selected if not checks[c].done))
