"""Physical ground truth. ONLY the evaluator and the count service are allowed to touch this.

The planner never gets a reference to PhysicalTruth. Inspections go through count(), which is
the one legit window into reality (same as a worker walking to the bin).
"""
from __future__ import annotations

from collections import defaultdict


class PhysicalTruth:
    def __init__(self, initial: dict, faults: list):
        self._qty = defaultdict(int, initial)
        self._faults = faults
        self._dup_refs = {f.ref for f in faults if f.kind == "DUPLICATE_POSTING"}
        self.count_calls = 0

    def apply(self, rec, delta: int):
        self._qty[rec] += delta
        if self._qty[rec] < 0:
            raise ValueError(f"physical stock went negative at {rec}")

    # --- the only reads planning code may trigger (via the engine's count service) ---------
    def count(self, rec) -> int:
        self.count_calls += 1
        return int(self._qty[rec])

    def review_ledger(self, ref: str) -> bool:
        """Paper/ledger review of a receipt reference: was it really posted twice?"""
        return ref in self._dup_refs

    # --- evaluator only ----------------------------------------------------------------------
    def quantity(self, rec) -> int:
        return int(self._qty[rec])

    def add_fault(self, fault):
        self._faults.append(fault)
        if fault.kind == "DUPLICATE_POSTING":
            self._dup_refs.add(fault.ref)

    @property
    def faults(self):
        return self._faults
