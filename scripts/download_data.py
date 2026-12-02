"""Download the footwear warehouse dataset files we use and check their SHA-256.

    python scripts/download_data.py

Files go to data/raw/footwear_warehouse/ (that folder is git-ignored, the license allows
redistribution but we'd rather not bloat the repo with 22 MB of CSVs).
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "footwear_warehouse"
API = "https://data.mendeley.com/public-api/datasets/pf2w725pw3/files?folder_id=root&version=1"
EXPECTED = {
    "Customer_Order.csv": "e28ae8ac9b368b9496b153fafb5af685bd94ba1530ffcb308dfcd5403601f325",
    "Picking_Wave.csv": "4065a8a94f68",
    "Product.csv": "416527e5260c",
    "Random_Storage.csv": "c9c2eb25ff24",
    "Storage_Location.csv": "2895d9da16b4",
    "README.txt": "123b25c62bcf",
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(API, timeout=60) as r:
        files = json.load(r)
    ok = True
    for f in files:
        name = f["filename"]
        if not (name.endswith(".csv") or name == "README.txt"):
            continue
        dest = OUT / name
        if not dest.exists() or sha(dest) != f["content_details"]["sha256_hash"]:
            print("downloading", name)
            urllib.request.urlretrieve(f["content_details"]["download_url"], dest)
        got = sha(dest)
        good = got == f["content_details"]["sha256_hash"] and got.startswith(EXPECTED.get(name, ""))
        ok &= good
        print(("ok  " if good else "BAD ") + name)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
