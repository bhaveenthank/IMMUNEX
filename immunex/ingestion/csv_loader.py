"""Loading a warehouse from plain CSV files (what most small warehouses can export from Excel).

Expected files (column names are case-insensitive, a mapping dict can rename them):
  bins.csv        bin_id, zone, level[, x, y, accessible]
  skus.csv        sku_id[, name]
  inventory.csv   sku_id, bin_id, qty
  events.csv      event_id, kind, sku, event_time, ... (see validation.EventRow)
"""
from __future__ import annotations

import io

import numpy as np
import pandas as pd

from immunex.ingestion.validation import validate_events
from immunex.simulator.layout import Bin, WarehouseProfile

REQUIRED = {
    "bins": ["bin_id", "zone", "level"],
    "skus": ["sku_id"],
    "inventory": ["sku_id", "bin_id", "qty"],
    "events": ["event_id", "kind", "sku", "event_time"],
}


def read_table(src, kind: str, mapping: dict | None = None) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src)
    df.columns = [c.strip().lower() for c in df.columns]
    if mapping:
        df = df.rename(columns={k.lower(): v for k, v in mapping.items()})
    missing = [c for c in REQUIRED[kind] if c not in df.columns]
    if missing:
        raise ValueError(f"{kind}: missing column(s) {', '.join(missing)}")
    return df


def validate_inventory(inv: pd.DataFrame, bins: set, skus: set):
    ok, bad = [], []
    for i, r in inv.iterrows():
        q = pd.to_numeric(r["qty"], errors="coerce")
        if pd.isna(q) or q < 0 or q != int(q):
            bad.append({"row": i, "reason": f"bad quantity '{r['qty']}'"})
        elif r["bin_id"] not in bins:
            bad.append({"row": i, "reason": f"unknown bin {r['bin_id']}"})
        elif r["sku_id"] not in skus:
            bad.append({"row": i, "reason": f"unknown SKU {r['sku_id']}"})
        else:
            ok.append((r["sku_id"], r["bin_id"], int(q)))
    return ok, bad


def profile_from_tables(bins_df, skus_df, inv_rows, adjacency_df=None, name="imported") -> WarehouseProfile:
    bins = {}
    for r in bins_df.itertuples():
        bins[str(r.bin_id)] = Bin(str(r.bin_id), str(r.zone), str(getattr(r, "aisle", r.zone)), int(getattr(r, "column", 0) or 0),
                                  int(r.level), float(getattr(r, "x", 0) or 0), float(getattr(r, "y", 0) or 0),
                                  bool(getattr(r, "accessible", True)))
    adjacency = {}
    if adjacency_df is not None:
        for r in adjacency_df.itertuples():
            adjacency.setdefault(str(r.bin_a), []).append(str(r.bin_b))
    skus = [str(s) for s in skus_df.sku_id]
    zone = {}
    for s, b, _ in inv_rows:
        zone.setdefault(s, bins[b].zone)
    first_zone = next(iter(bins.values())).zone
    hourly = np.zeros(24)
    hourly[6:22] = 1
    return WarehouseProfile(name, bins, adjacency, skus, {s: zone.get(s, first_zone) for s in skus},
                            np.ones(len(skus)) / len(skus), {(s, b): q for s, b, q in inv_rows},
                            np.array([1]), np.array([1.0]), (1, 1), (1, 1), hourly / hourly.sum(),
                            source=f"{name} (user CSV import)")


def load_events(df: pd.DataFrame, known_bins: set, known_skus: set):
    rows = df.replace({np.nan: None}).to_dict("records")
    return validate_events(rows, known_bins, known_skus)
