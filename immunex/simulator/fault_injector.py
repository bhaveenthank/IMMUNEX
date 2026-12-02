"""Fault drawing. The generator asks this module "should this operation go wrong, and how?".

Faults are stored in an evaluator-only registry. The planner only ever sees the (possibly
broken) WMS events, never the Fault objects.
"""
from __future__ import annotations

import numpy as np

from immunex import types as T

RECEIPT_FAULTS = [T.WRONG_BIN, T.DUPLICATE_POSTING, T.MISSED_RECEIPT]
TRANSFER_FAULTS = [T.HIDDEN_TRANSFER, T.PARTIAL_TRANSFER, T.DELAYED_CONFIRMATION]


class FaultInjector:
    def __init__(self, cfg: dict, rng: np.random.Generator):
        f = cfg["faults"]
        self.rate = float(f["rate"])
        self.pick_rate = self.rate * float(f["pick_factor"])
        self.rng = rng
        self.receipt_p = np.array([f["receipt_mix"][k] for k in RECEIPT_FAULTS], dtype=float)
        self.receipt_p /= self.receipt_p.sum()
        self.transfer_p = np.array([f["transfer_mix"][k] for k in TRANSFER_FAULTS], dtype=float)
        self.transfer_p /= self.transfer_p.sum()
        self.registry: list[T.Fault] = []
        self._n = 0

    def draw(self, op: str):
        """Returns a fault kind or None. Always consumes the same random numbers for a given op
        so changing a mix weight doesnt shift the whole stream."""
        u = self.rng.random()
        v = self.rng.random()
        if op == "pick":
            return T.SHRINKAGE if u < self.pick_rate else None
        if u >= self.rate:
            return None
        if op == "receipt":
            return RECEIPT_FAULTS[int(np.searchsorted(np.cumsum(self.receipt_p), v, side="right").clip(0, 2))]
        if op == "transfer":
            return TRANSFER_FAULTS[int(np.searchsorted(np.cumsum(self.transfer_p), v, side="right").clip(0, 2))]
        if op == "return":
            return T.RETURN_MISPLACED
        return None

    def register(self, kind, time, sku, records, transient=False, resolve_time=None, ref=None, **detail) -> T.Fault:
        self._n += 1
        f = T.Fault(f"FAULT-{self._n:05d}", kind, float(time), sku, list(records), transient, resolve_time, ref, detail)
        self.registry.append(f)
        return f
