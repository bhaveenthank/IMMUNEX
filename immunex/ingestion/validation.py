"""Event validation for imported warehouse data (pydantic models + a few cross checks).

Hard rejects: missing required fields, unknown kinds, bad quantities, unknown bins/SKUs,
negative receipt quantities, exact duplicate event ids.
Flags only (kept, but reported): semantic duplicates, i.e. two different event ids for the
same receipt reference + bin + qty. Those can be legit, so we let the investigation decide.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from immunex import types as T


class EventRow(BaseModel):
    event_id: str
    kind: str
    sku: str
    event_time: float
    ingest_time: Optional[float] = None
    bin: Optional[str] = None
    src: Optional[str] = None
    dst: Optional[str] = None
    qty: int = 0
    requested: int = 0
    ref: Optional[str] = None
    status: Optional[str] = None
    source_system: str = "CSV_IMPORT"

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        v = v.strip().upper()
        if v not in T.EVENT_KINDS:
            raise ValueError(f"unknown event kind '{v}'")
        return v

    @field_validator("event_id", "sku")
    @classmethod
    def _nonempty(cls, v):
        if not str(v).strip():
            raise ValueError("must not be empty")
        return str(v).strip()

    @model_validator(mode="after")
    def _shape(self):
        if self.ingest_time is None:
            self.ingest_time = self.event_time
        if self.ingest_time < self.event_time:
            raise ValueError("ingest_time is before event_time")
        if self.kind in (T.RECEIPT, T.RETURN) and self.qty <= 0:
            raise ValueError("receipt/return quantity must be positive")
        if self.kind in (T.TRANSFER_START, T.TRANSFER_CONFIRM) and (not self.src or self.qty <= 0):
            raise ValueError("transfer needs a source bin and a positive quantity")
        if self.kind in (T.PICK, T.RECEIPT, T.RETURN, T.SCAN, T.ORDER_CREATED) and not self.bin:
            raise ValueError("bin is required for this event kind")
        if self.qty < 0:
            raise ValueError("quantity cannot be negative")
        return self


def validate_events(rows: list, known_bins: set, known_skus: set | None = None):
    """rows: list of dicts. Returns (events, rejected, warnings)."""
    events, rejected, warnings = [], [], []
    seen = set()
    sem = defaultdict(list)
    for i, raw in enumerate(rows):
        try:
            r = EventRow(**{k: v for k, v in raw.items() if v is not None and v == v})
        except ValidationError as exc:
            rejected.append({"row": i, "event_id": raw.get("event_id"), "reason": "; ".join(e["msg"] for e in exc.errors())})
            continue
        bins = [b for b in (r.bin, r.src, r.dst) if b]
        bad = [b for b in bins if b not in known_bins]
        if bad:
            rejected.append({"row": i, "event_id": r.event_id, "reason": f"unknown bin(s): {', '.join(bad)}"})
            continue
        if known_skus is not None and r.sku not in known_skus:
            rejected.append({"row": i, "event_id": r.event_id, "reason": f"unknown SKU {r.sku}"})
            continue
        if r.event_id in seen:
            rejected.append({"row": i, "event_id": r.event_id, "reason": "duplicate event_id (already imported)"})
            continue
        seen.add(r.event_id)
        e = T.Event(**r.model_dump())
        if e.kind == T.RECEIPT and e.ref:
            sem[(e.ref, e.bin, e.sku)].append(e.event_id)
        events.append(e)
    for key, ids in sem.items():
        if len(ids) > 1:
            warnings.append({"type": "semantic_duplicate", "ref": key[0], "bin": key[1], "sku": key[2], "event_ids": ids})
    return events, rejected, warnings
