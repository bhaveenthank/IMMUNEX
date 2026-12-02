"""Printable QR labels for the physical demo shelf.

    python scripts/make_labels.py A11 A12 A13 B07 B08 B09 --skus P001 P002 P003
    -> report/labels/labels.png  (print on A4, cut, stick on the boxes / shelf)

Bin labels encode BIN-<id>, product labels SKU-<id>. Any phone camera can read them.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import qrcode  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bins", nargs="*", default=["A11", "A12", "A13", "B07", "B08", "B09"])
    ap.add_argument("--skus", nargs="*", default=["P001", "P002", "P003"])
    a = ap.parse_args()
    codes = [f"BIN-{b}" for b in a.bins] + [f"SKU-{s}" for s in a.skus]
    cols = 4
    rows = (len(codes) + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(8.27, 2.6 * rows))
    for ax in axes.flat:
        ax.axis("off")
    for ax, code in zip(axes.flat, codes):
        ax.imshow(qrcode.make(code).get_image(), cmap="gray")
        ax.set_title(code, fontsize=14, fontweight="bold")
    out = ROOT / "report" / "labels"
    out.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out / "labels.png", dpi=200)
    print("written", out / "labels.png")


if __name__ == "__main__":
    main()
