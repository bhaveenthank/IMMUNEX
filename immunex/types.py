"""Small shared data types used across IMMUNEX.

Time everywhere is "minutes since the simulation started" (a float). Day d covers
[d*1440, (d+1)*1440). Keeping it as plain numbers made the simulator a lot easier to debug.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

MIN_PER_DAY = 1440.0

# event kinds the planner can see
RECEIPT = "RECEIPT"
TRANSFER_START = "TRANSFER_START"
TRANSFER_CONFIRM = "TRANSFER_CONFIRM"
ORDER_CREATED = "ORDER_CREATED"
PICK = "PICK"
RETURN = "RETURN"
SCAN = "SCAN"
FEED_GAP = "FEED_GAP"
EVENT_KINDS = {RECEIPT, TRANSFER_START, TRANSFER_CONFIRM, ORDER_CREATED, PICK, RETURN, SCAN, FEED_GAP}

# fault kinds (evaluator only, never handed to the planner)
HIDDEN_TRANSFER = "UNCONFIRMED_TRANSFER"
PARTIAL_TRANSFER = "PARTIAL_TRANSFER"
DELAYED_CONFIRMATION = "DELAYED_CONFIRMATION"
WRONG_BIN = "WRONG_BIN_PUTAWAY"
DUPLICATE_POSTING = "DUPLICATE_POSTING"
MISSED_RECEIPT = "MISSED_RECEIPT_POSTING"
RETURN_MISPLACED = "RETURN_MISPLACED"
SHRINKAGE = "UNRECORDED_LOSS"


def rec_str(rec) -> str:
    return f"{rec[0]}@{rec[1]}"


def count_check_id(rec) -> str:
    return f"COUNT:{rec[0]}:{rec[1]}"


def review_check_id(ref: str) -> str:
    return f"REVIEW:{ref}"


def parse_check_id(check_id: str):
    """COUNT:P001:A12 -> ("COUNT", ("P001", "A12")), REVIEW:GRN-1 -> ("REVIEW", "GRN-1")"""
    kind, rest = check_id.split(":", 1)
    if kind == "COUNT":
        sku, b = rest.rsplit(":", 1)
        return kind, (sku, b)
    return kind, rest


def fmt_time(t: float) -> str:
    d = int(t // MIN_PER_DAY)
    m = int(t - d * MIN_PER_DAY)
    return f"D{d + 1:02d} {m // 60:02d}:{m % 60:02d}"


@dataclass(slots=True)
class Event:
    event_id: str
    kind: str
    sku: str
    event_time: float
    ingest_time: float
    bin: Optional[str] = None
    src: Optional[str] = None
    dst: Optional[str] = None
    qty: int = 0
    requested: int = 0
    ref: Optional[str] = None
    status: Optional[str] = None
    zone: Optional[str] = None
    end_time: Optional[float] = None
    source_system: str = "SIM_WMS"

    def records(self):
        if self.kind in (TRANSFER_START, TRANSFER_CONFIRM):
            out = []
            if self.src:
                out.append((self.sku, self.src))
            if self.dst:
                out.append((self.sku, self.dst))
            return out
        if self.kind == FEED_GAP or not self.bin:
            return []
        return [(self.sku, self.bin)]

    def to_dict(self):
        return {k: getattr(self, k) for k in self.__slots__}


@dataclass
class Fault:
    fault_id: str
    kind: str
    time: float
    sku: str
    records: list
    transient: bool = False
    resolve_time: Optional[float] = None
    ref: Optional[str] = None
    detail: dict = field(default_factory=dict)


@dataclass
class Observation:
    obs_id: str
    rec: tuple
    observed: int
    recorded: int
    version: int
    time: float
    source: str = "simulation"   # simulation | manual
    exploration: bool = False

    @property
    def diff(self) -> int:
        return self.observed - self.recorded
