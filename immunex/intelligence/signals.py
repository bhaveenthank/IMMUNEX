"""Danger and safe signal extraction (the "dendritic cell" part of IMMUNEX).

For one SKU-bin record at decision time t we build 7 numbers:
  danger: failed_pick, overdue_transfer, duplicate_event, incompatible_scan
  safe:   verified_count, completed_movement
  other:  missing_data (a feed gap touched this zone, so absence of evidence means less)

Each danger/safe signal is a sum of time-decayed contributions, 2^(-dt/24h), capped at 1.
Only planner-visible things are used: the event store, the mock WMS and our own past counts.
Nothing here can see physical stock or the fault registry.
"""
from __future__ import annotations

import numpy as np

from immunex import types as T

FEATURES = ["failed_pick", "overdue_transfer", "duplicate_event", "incompatible_scan",
            "verified_count", "completed_movement", "missing_data"]
DANGER = FEATURES[:4]
SAFE = FEATURES[4:6]


def decay(dt_min: float, half_life_h: float) -> float:
    return float(2.0 ** (-max(dt_min, 0.0) / 60.0 / half_life_h))


def record_features(store, wms, last_obs: dict, zone: str, rec, t: float, risk_cfg: dict) -> np.ndarray:
    window = risk_cfg["lookback_days"] * T.MIN_PER_DAY
    hl = risk_cfg["half_life_hours"]
    grace = risk_cfg["grace_minutes"]
    fp = ov = dup = inc = comp = 0.0
    seen_refs = {}
    rec_qty = wms.get(rec)
    for e in reversed(store.events_for(rec)):
        if e.ingest_time < t - window - T.MIN_PER_DAY:
            break
        if e.event_time < t - window or e.ingest_time > t:
            continue
        k = e.kind
        if k == T.PICK:
            if e.status == "SHORT":
                fp += decay(t - e.event_time, hl)
        elif k == T.TRANSFER_START:
            if store.is_confirmed(e.ref, t):
                c = store.confirms[e.ref]
                comp += decay(t - c.event_time, hl)
            elif t - e.event_time > grace:
                ov += decay(t - e.event_time, hl)
        elif k in (T.RECEIPT, T.RETURN):
            seen_refs[e.ref] = seen_refs.get(e.ref, 0) + 1
            if seen_refs[e.ref] >= 2:
                dup += decay(t - e.event_time, hl)
        elif k == T.SCAN:
            if rec_qty <= 0:
                inc += decay(t - e.event_time, hl)
    ver = 0.0
    lo = last_obs.get(rec)
    if lo is not None:
        ot, matched, overs = lo
        # a count only reassures us while nothing has touched the record since
        if matched and overs == wms.version(rec) and t - ot <= window:
            ver = decay(t - ot, hl)
    miss = 1.0 if store.gap_in_window(zone, t, window) else 0.0
    return np.array([min(1.0, fp), min(1.0, ov), min(1.0, dup), min(1.0, inc), min(1.0, ver), min(1.0, comp), miss])


def features_for(store, wms, last_obs, zone_of, records, t, risk_cfg) -> dict:
    return {r: record_features(store, wms, last_obs, zone_of[r[1]], r, t, risk_cfg) for r in records}
