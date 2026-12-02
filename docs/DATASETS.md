# Datasets

| Dataset | Origin | What we use it for | License / status |
|---|---|---|---|
| NEXUS challenge profile | Round 2 brief | problem framing, requirements | organiser provided |
| Footwear warehouse dataset v1 | Mendeley Data, DOI 10.17632/pf2w725pw3.1 (Furlan de Assis, 2024) | real layout, SKU ids, demand mix, hourly pattern, starting placement | CC BY 4.0 |
| IMMUNEX synthetic benchmark v1 | made by us (`immunex/simulator`) | controlled discrepancy experiments with known ground truth | synthetic, ours |
| Physical shelf observations | our own small experiment (see `docs/PHYSICAL_SHELF.md`) | checking the count/approve flow outside the simulator | original, to be collected |

We looked at a few others (Zenodo item picking 10.5281/zenodo.14211836, UCI Online Retail, OCEL 2.0 logistics logs) but didnt use them, so they are not claimed as inputs anywhere.

## Footwear dataset - what we actually did

- Downloaded with `scripts/download_data.py` on 2 Dec 2026, every file checked against the SHA-256 published by the Mendeley API (full hashes in `data/manifests/footwear_warehouse_v1.yaml`).
- Raw files are not in git (`data/raw/` is ignored). The processed files in `data/processed/footwear_warehouse/` are, so the app works without downloading anything.
- Profiling (`profile_report.json`): 2,292 locations (846 / 846 / 300 / 300 on levels 1-4), 122,370 order lines from 5 Jan to 19 Oct 2023, 208 references, about 2.5k reference/size SKUs.
- Things we noticed:
  - the storage files hold `reference;size` per slot. The README says `reference;quantity`, but 25% of the second values are fractional (9.5, 10.5) and they range 4-16, which only makes sense as shoe sizes. We count slots as units.
  - Customer_Order sizes lose the decimal point (105 = 10.5).
  - one location (K-23-40) has z = 3 although the code says level 4. We trust the code.
- Transformations: see the manifest. Short version: 4 aisles become 4 zones, 200 bins (152 reachable by hand), 400 most ordered SKUs, adjacency from real coordinates, operator and customer columns dropped.

What the dataset is **not**: it has no inventory error labels and no record vs physical comparison. Every discrepancy in our footwear runs is injected by our simulator. The right way to describe it is:

> a semi-synthetic inventory discrepancy benchmark built on public industrial warehouse layout and order data, with simulated inventory states, transaction faults and inspection observations.

Never call it an experiment inside the original warehouse.

## Synthetic benchmark

All numbers in `config/warehouse.yaml` are design assumptions from Round 1 (4 zones, 200 bins, 400 SKUs, 600 starting records, ~330 transactions a day, 45 min audit, 3-4 min per count, 0.5 / 2 / 5% fault rates). The 2% is our "normal" assumption, not an industry error rate.
