"""Planner-side event ledger with a few indexes.

Only events that were actually ingested end up here, so anything the planner computes from the
store automatically respects "event_time vs ingestion_time" (an event that happened at 09:30 but
arrived at 10:30 is simply not here yet at 10:00).
"""
from __future__ import annotations

from collections import defaultdict

from immunex import types as T


class EventStore:
    def __init__(self, zone_of: dict):
        self.zone_of = zone_of
        self.by_id: dict = {}
        self.by_rec = defaultdict(list)
        self.starts: dict = {}           # MOV ref -> TRANSFER_START event
        self.confirms: dict = {}         # MOV ref -> TRANSFER_CONFIRM event
        self.receipt_refs = defaultdict(list)   # (rec, ref) -> [events]
        self.orders: dict = {}
        self.picked_orders: set = set()
        self.short_picks: list = []
        self.zone_gaps = defaultdict(list)
        self.sku_pick_volume = defaultdict(int)
        self.all: list = []
        self.duplicates_rejected = 0

    def ingest(self, e: T.Event) -> bool:
        """Returns False if this exact event_id was already ingested (idempotent import)."""
        if e.event_id in self.by_id:
            self.duplicates_rejected += 1
            return False
        self.by_id[e.event_id] = e
        self.all.append(e)
        k = e.kind
        if k == T.FEED_GAP:
            self.zone_gaps[e.zone].append((e.event_time, e.end_time))
            return True
        if k == T.TRANSFER_START:
            self.starts[e.ref] = e
        elif k == T.TRANSFER_CONFIRM:
            self.confirms[e.ref] = e
            return True          # confirmations are looked up through the start event
        elif k in (T.RECEIPT, T.RETURN):
            self.receipt_refs[((e.sku, e.bin), e.ref)].append(e)
        elif k == T.ORDER_CREATED:
            self.orders[e.ref] = e
        elif k == T.PICK:
            self.picked_orders.add(e.ref)
            self.sku_pick_volume[e.sku] += e.qty
            if e.status == "SHORT":
                self.short_picks.append(e)
        for rec in e.records():
            self.by_rec[rec].append(e)
        return True

    def events_for(self, rec):
        return self.by_rec.get(rec, [])

    def is_confirmed(self, ref: str, t: float) -> bool:
        c = self.confirms.get(ref)
        return c is not None and c.ingest_time <= t

    def open_orders(self, sku: str, t: float) -> int:
        n = 0
        for oid, o in self.orders.items():
            if o.sku == sku and o.event_time <= t and oid not in self.picked_orders:
                n += 1
        return n

    def open_orders_by_sku(self, t: float) -> dict:
        out = defaultdict(int)
        for oid, o in self.orders.items():
            if o.event_time <= t and oid not in self.picked_orders:
                out[o.sku] += 1
        return out

    def pending_transfer(self, rec, t: float, max_age: float) -> bool:
        """Is there a visible, still unconfirmed transfer on this record that is younger than max_age?"""
        for e in reversed(self.by_rec.get(rec, [])):
            if t - e.event_time > max_age:
                break
            if e.kind == T.TRANSFER_START and not self.is_confirmed(e.ref, t):
                return True
        return False

    def gap_in_window(self, zone: str, t: float, window: float) -> bool:
        return any(b >= t - window and a <= t for a, b in self.zone_gaps.get(zone, []))
