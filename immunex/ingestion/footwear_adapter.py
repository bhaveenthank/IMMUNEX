"""Adapter for the public footwear warehouse dataset (Mendeley Data, DOI 10.17632/pf2w725pw3.1, CC BY 4.0).

What we take from it (real, WMS-derived):
  * location codes + x/y coordinates  -> bin master + adjacency (Storage_Location.csv)
  * reference + size                  -> SKU master (one SKU per reference/size pair)
  * order lines                       -> demand weights, order line quantity mix, hourly profile (Customer_Order.csv)
  * Random_Storage.csv slots          -> starting stock placement (the authors say this storage
                                         configuration is itself simulated, we keep that label)

What we do NOT take: the operator column (dropped on purpose), any inventory error labels (there
are none in the dataset). Discrepancies are injected by our simulator later.

Things we found while profiling the raw files (also written to profile_report.json):
  * the storage files hold "reference;size" in each slot, not "reference;quantity" as the
    dataset README says (values like 9.5 and 10.5 are shoe sizes). So stock per sku-bin =
    number of slots holding that reference/size.
  * Customer_Order sizes drop the decimal point (105 = 10.5, 95 = 9.5).
  * location code = AISLE-BAY-LP, L = level (1-4), P = position. Levels 3-4 are upper
    replenishment levels, we mark them not accessible for manual counts. A few rows have a z
    value that disagrees with the level digit (e.g. K-23-40 has z=3), we trust the code.

Sub-warehouse: aisles K, L, M, N become zones, 50 contiguous locations each = 200 bins, same
scale as our Round 1 synthetic warehouse so results are comparable.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ZONES = ["K", "L", "M", "N"]
PER_ZONE = 50
MAX_SKUS = 400


def norm_size(v) -> str:
    x = float(v)
    if x >= 30:          # 105 -> 10.5
        x = x / 10.0
    return f"{x:g}"


def sku_id(ref, size) -> str:
    return f"{str(ref).strip()}-S{norm_size(size)}"


def parse_location(code: str):
    a, bay, lp = code.strip().split("-")
    return a, int(bay), int(lp[0]), int(lp[1])


def build(raw: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    report = {}

    sl = pd.read_csv(raw / "Storage_Location.csv")
    parsed = sl.originalLocation.map(parse_location)
    sl["aisle"] = parsed.map(lambda p: p[0])
    sl["bay"] = parsed.map(lambda p: p[1])
    sl["level"] = parsed.map(lambda p: p[2])
    sl["pos"] = parsed.map(lambda p: p[3])
    report["locations_total"] = int(len(sl))
    report["locations_by_level"] = {int(k): int(v) for k, v in sl.level.value_counts().sort_index().items()}
    report["z_level_mismatches"] = int((sl.z != sl.level).sum())

    picked = []
    for z in ZONES:
        a = sl[sl.aisle == z].sort_values(["y", "x", "level"])
        picked.append(a.head(PER_ZONE))
    bins = pd.concat(picked)
    bins = pd.DataFrame({
        "bin_id": bins.originalLocation.str.strip(), "zone": bins.aisle, "aisle": bins.aisle + "-" + bins.y.astype(str),
        "column": bins.bay, "level": bins.level, "x": bins.x, "y": bins.y, "accessible": bins.level <= 2,
    })
    bins.to_csv(out / "bins.csv", index=False)

    # adjacency from real coordinates: same aisle face and level, neighbouring slot (<= 18 m units
    # apart along x), or directly above/below on the manual levels
    adj = []
    rows = bins.to_dict("records")
    for i, r in enumerate(rows):
        for s in rows[i + 1:]:
            if r["zone"] != s["zone"] or r["y"] != s["y"]:
                continue
            same_level = r["level"] == s["level"] and 0 < abs(r["x"] - s["x"]) <= 18
            stacked = r["x"] == s["x"] and abs(r["level"] - s["level"]) == 1 and max(r["level"], s["level"]) <= 2
            if same_level or stacked:
                adj += [(r["bin_id"], s["bin_id"]), (s["bin_id"], r["bin_id"])]
    pd.DataFrame(adj, columns=["bin_a", "bin_b"]).to_csv(out / "adjacency.csv", index=False)

    co = pd.read_csv(raw / "Customer_Order.csv", sep=";", encoding="utf-8-sig")
    co.columns = [c.strip() for c in co.columns]
    co = co.drop(columns=["operator", "codCustomer"])          # not needed, and not ours to keep
    co["sku_id"] = [sku_id(r, s) for r, s in zip(co.Reference, co["Size (US)"])]
    co["dt"] = pd.to_datetime(co.creationDate, format="%d/%m/%Y %H:%M")
    report["order_lines"] = int(len(co))
    report["order_date_range"] = [str(co.dt.min()), str(co.dt.max())]
    report["order_skus"] = int(co.sku_id.nunique())
    report["order_references"] = int(co.Reference.nunique())
    demand = co.groupby("sku_id").size()

    rs = pd.read_csv(raw / "Random_Storage.csv")
    keep = set(bins.bin_id)
    slots = Counter()
    size_values = []
    for r in rs.itertuples(index=False):
        loc = str(r[0]).strip()
        if loc not in keep:
            continue
        for cell in r[1:]:
            if isinstance(cell, str) and ";" in cell:
                ref, size = cell.split(";")
                size_values.append(float(size))
                slots[(sku_id(ref, size), loc)] += 1
    report["slot_second_field_fractional_share"] = float(np.mean([v % 1 != 0 for v in size_values])) if size_values else 0.0
    report["slot_second_field_range"] = [float(min(size_values)), float(max(size_values))] if size_values else []

    inv = pd.DataFrame([(s, b, q) for (s, b), q in slots.items()], columns=["sku_id", "bin_id", "qty"])
    inv["demand"] = inv.sku_id.map(demand).fillna(0)
    top = (inv.groupby("sku_id").demand.first().sort_values(ascending=False).head(MAX_SKUS).index)
    inv = inv[inv.sku_id.isin(top)].drop(columns="demand")
    inv.to_csv(out / "initial_inventory.csv", index=False)

    zone_of = dict(zip(bins.bin_id, bins.zone))
    home = inv.sort_values("qty", ascending=False).groupby("sku_id").bin_id.first().map(zone_of)
    skus = pd.DataFrame({"sku_id": sorted(top)})
    skus["reference"] = skus.sku_id.str.rsplit("-S", n=1).str[0]
    skus["size_us"] = skus.sku_id.str.rsplit("-S", n=1).str[1]
    skus["name"] = "Footwear ref " + skus.reference + " size " + skus.size_us
    skus["demand_weight"] = skus.sku_id.map(demand).fillna(0) + 1.0
    skus["home_zone"] = skus.sku_id.map(home)
    skus.to_csv(out / "skus.csv", index=False)

    q = co["quantity (units)"].clip(lower=1, upper=12).astype(int)
    oq = q.value_counts(normalize=True).sort_index()
    pd.DataFrame({"qty": oq.index, "share": oq.values}).to_csv(out / "order_qty_distribution.csv", index=False)
    hr = co.dt.dt.hour.value_counts(normalize=True).sort_index()
    pd.DataFrame({"hour": hr.index, "share": hr.values}).to_csv(out / "hourly_profile.csv", index=False)

    report.update({
        "selected_bins": int(len(bins)), "selected_accessible_bins": int(bins.accessible.sum()),
        "adjacency_pairs": len(adj) // 2, "selected_skus": int(len(skus)), "initial_records": int(len(inv)),
        "initial_units": int(inv.qty.sum()), "order_qty_mean_clipped": float((q).mean()),
        "dropped_columns": ["operator", "codCustomer"],
        "notes": [
            "storage slots are reference;size (README says reference;quantity) - qty = number of slots",
            "Customer_Order sizes lose the decimal point (105 -> 10.5)",
            "levels 3-4 marked inaccessible for manual counting",
            "Random_Storage is a simulated storage configuration according to the dataset authors",
        ],
    })
    (out / "profile_report.json").write_text(json.dumps(report, indent=2))
    return report
