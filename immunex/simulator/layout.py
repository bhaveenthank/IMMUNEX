"""Warehouse profiles: bins, adjacency, SKUs, demand and starting stock.

Two kinds:
  * synthetic  - the 4 zone / 200 bin / 400 SKU warehouse from our Round 1 proposal
  * footwear   - built from the public footwear warehouse dataset (see ingestion/footwear_adapter.py)
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from immunex.config import ROOT


@dataclass
class Bin:
    bin_id: str
    zone: str
    aisle: str
    column: int
    level: int
    x: float
    y: float
    accessible: bool = True


@dataclass
class WarehouseProfile:
    name: str
    bins: dict
    adjacency: dict
    skus: list
    sku_zone: dict
    demand: np.ndarray
    initial: dict
    order_qty_values: np.ndarray
    order_qty_probs: np.ndarray
    receipt_qty: tuple
    return_qty: tuple
    hourly: np.ndarray
    sku_names: dict = field(default_factory=dict)
    source: str = "synthetic"
    count_cost_base: int = 3
    max_skus_per_bin: int = 4

    def __post_init__(self):
        self.zone_bins = defaultdict(list)
        for b in self.bins.values():
            self.zone_bins[b.zone].append(b.bin_id)
        self.sku_index = {s: i for i, s in enumerate(self.skus)}

    def zone_of(self, bin_id: str) -> str:
        return self.bins[bin_id].zone

    def count_cost(self, bin_id: str) -> int:
        # simple cost model (assumption): 3 min on the floor level, +1 per level up
        return int(self.count_cost_base + (self.bins[bin_id].level - 1))

    def zone_map(self) -> dict:
        return {b: v.zone for b, v in self.bins.items()}


def _zipf_weights(n, a, rng):
    w = 1.0 / np.arange(1, n + 1) ** a
    rng.shuffle(w)
    return w / w.sum()


def synthetic_profile(cfg: dict, seed: int = 0) -> WarehouseProfile:
    """Round 1 warehouse. Layout is fixed, stock placement and demand weights depend on seed."""
    w = cfg["warehouse"]
    rng = np.random.default_rng([seed, 11])
    zones = w["zones"]
    bins, adjacency = {}, defaultdict(list)
    grid = {}
    for z in zones:
        idx = 0
        for a in range(1, w["aisles_per_zone"] + 1):
            for c in range(1, w["columns_per_aisle"] + 1):
                for lv in range(1, w["levels"] + 1):
                    idx += 1
                    bid = f"{z}{idx:02d}"
                    bins[bid] = Bin(bid, z, f"{z}-{a}", c, lv, x=c * 2.0, y=a * 4.0 + zones.index(z) * 30)
                    grid[(z, a, c, lv)] = bid
    for (z, a, c, lv), bid in grid.items():
        for nb in [(z, a, c - 1, lv), (z, a, c + 1, lv), (z, a, c, lv - 1), (z, a, c, lv + 1)]:
            if nb in grid:
                adjacency[bid].append(grid[nb])

    n_skus = w["n_skus"]
    skus = [f"P{i:03d}" for i in range(1, n_skus + 1)]
    sku_zone = {s: zones[i % len(zones)] for i, s in enumerate(skus)}
    demand = _zipf_weights(n_skus, w["demand_zipf"], rng)

    zone_bins = defaultdict(list)
    for b in bins.values():
        zone_bins[b.zone].append(b.bin_id)
    load = defaultdict(int)
    initial = {}
    lo, hi = w["initial_qty"]

    def place(sku):
        cands = [b for b in zone_bins[sku_zone[sku]] if load[b] < w["max_skus_per_bin"] and (sku, b) not in initial]
        b = cands[rng.integers(len(cands))]
        load[b] += 1
        initial[(sku, b)] = int(rng.integers(lo, hi + 1))

    for s in skus:
        place(s)
    extra = w["n_records"] - len(skus)
    for s in rng.choice(skus, size=extra, replace=False):
        place(str(s))

    vals = np.arange(1, 13)
    probs = 0.75 ** (vals - 1)
    probs = probs / probs.sum()
    hourly = np.zeros(24)
    h0, h1 = cfg["simulation"]["shift_hours"]
    hourly[h0:h1] = 1.0
    return WarehouseProfile(
        name="synthetic", bins=bins, adjacency=dict(adjacency), skus=skus, sku_zone=sku_zone,
        demand=demand, initial=initial, order_qty_values=vals, order_qty_probs=probs,
        receipt_qty=tuple(w["receipt_qty"]), return_qty=tuple(w["return_qty"]), hourly=hourly / hourly.sum(),
        sku_names={s: f"Synthetic item {s}" for s in skus}, source="synthetic (team generated)",
        count_cost_base=cfg["audit"]["count_cost_base"], max_skus_per_bin=w["max_skus_per_bin"],
    )


FOOTWEAR_DIR = ROOT / "data" / "processed" / "footwear_warehouse"


def footwear_profile(cfg: dict, seed: int = 0, folder: Path = FOOTWEAR_DIR) -> WarehouseProfile:
    """Semi-synthetic profile from the processed footwear dataset files (run scripts/prepare_data.py first)."""
    bins_df = pd.read_csv(folder / "bins.csv")
    adj_df = pd.read_csv(folder / "adjacency.csv")
    skus_df = pd.read_csv(folder / "skus.csv")
    inv_df = pd.read_csv(folder / "initial_inventory.csv")
    oq = pd.read_csv(folder / "order_qty_distribution.csv")
    hr = pd.read_csv(folder / "hourly_profile.csv")

    bins = {
        r.bin_id: Bin(r.bin_id, r.zone, r.aisle, int(r.column), int(r.level), float(r.x), float(r.y), bool(r.accessible))
        for r in bins_df.itertuples()
    }
    adjacency = defaultdict(list)
    for r in adj_df.itertuples():
        adjacency[r.bin_a].append(r.bin_b)
    skus = skus_df.sku_id.tolist()
    demand = skus_df.demand_weight.to_numpy(dtype=float)
    demand = demand / demand.sum()
    sku_zone = dict(zip(skus_df.sku_id, skus_df.home_zone))
    initial = {(r.sku_id, r.bin_id): int(r.qty) for r in inv_df.itertuples()}
    hourly = np.zeros(24)
    for r in hr.itertuples():
        hourly[int(r.hour)] = float(r.share)
    w = cfg["warehouse"]
    return WarehouseProfile(
        name="footwear", bins=bins, adjacency=dict(adjacency), skus=skus, sku_zone=sku_zone,
        demand=demand, initial=initial, order_qty_values=oq.qty.to_numpy(), order_qty_probs=(oq.share / oq.share.sum()).to_numpy(),
        receipt_qty=tuple(w["receipt_qty"]), return_qty=tuple(w["return_qty"]), hourly=hourly / hourly.sum(),
        sku_names=dict(zip(skus_df.sku_id, skus_df.name)), source="footwear_warehouse_v1 (Mendeley, CC BY 4.0) + synthetic operations",
        count_cost_base=cfg["audit"]["count_cost_base"], max_skus_per_bin=18,
    )


def load_profile(cfg: dict, seed: int = 0) -> WarehouseProfile:
    if cfg.get("profile") == "footwear":
        return footwear_profile(cfg, seed)
    return synthetic_profile(cfg, seed)
