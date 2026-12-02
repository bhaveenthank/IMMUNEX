"""Raw footwear dataset -> data/processed/footwear_warehouse/*.csv + profile_report.json

    python scripts/download_data.py   # once
    python scripts/prepare_data.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from immunex.ingestion.footwear_adapter import build  # noqa: E402

if __name__ == "__main__":
    rep = build(ROOT / "data" / "raw" / "footwear_warehouse", ROOT / "data" / "processed" / "footwear_warehouse")
    print(json.dumps(rep, indent=2))
