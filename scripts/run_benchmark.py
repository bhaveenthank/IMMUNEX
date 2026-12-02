"""Run the full experiment plan in parallel and write results/*.csv.

    python scripts/run_benchmark.py              # everything (~5-10 min on a laptop)
    python scripts/run_benchmark.py --quick      # 2 seeds, for a smoke test
    python scripts/run_benchmark.py --only main

Held-out test seeds are 100-109. Dev seeds 0-9 were only used for training and tuning.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluation.baselines import ABLATIONS, MAIN_POLICIES  # noqa: E402
from evaluation.benchmark import git_commit, run_job  # noqa: E402

TEST_SEEDS = list(range(100, 110))


def plan(seeds, only=None):
    jobs = []
    groups = {
        "main": [("synthetic", sc, MAIN_POLICIES) for sc in ["low", "normal", "high", "stress"]],
        "footwear": [("footwear", sc, MAIN_POLICIES) for sc in ["normal", "stress"]],
        "ablation": [("synthetic", sc, ["gira"] + list(ABLATIONS)) for sc in ["normal", "stress"]],
        "nature_lens": [("synthetic", "nature_lens", ["risk_rank", "gira", "gira_no_safe"])],
    }
    for tag, items in groups.items():
        if only and tag not in only:
            continue
        for ds, sc, pols in items:
            for s in seeds:
                jobs.append({"dataset": ds, "scenario": sc, "seed": s, "policies": pols, "tag": tag})
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args()
    seeds = TEST_SEEDS[:2] if a.quick else TEST_SEEDS
    commit = git_commit()
    jobs = plan(seeds, a.only)
    for j in jobs:
        j["commit"] = commit
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rows, daily = [], []
    with Pool(a.workers) as pool:
        for i, (r, d) in enumerate(pool.imap_unordered(run_job, jobs), 1):
            rows += r
            daily += d
            print(f"[{i}/{len(jobs)}] {r[0]['experiment']} {r[0]['run_id'].rsplit('-', 1)[0]}  ({time.time() - t0:.0f}s)", flush=True)
    runs = pd.DataFrame(rows).sort_values(["experiment", "dataset_id", "scenario", "seed", "policy"])
    runs.to_csv(out / "runs.csv", index=False)
    pd.DataFrame(daily).sort_values(["experiment", "run_id", "day"]).to_csv(out / "daily.csv", index=False)
    import numpy, ortools, scipy, networkx
    manifest = {"finished": time.strftime("%Y-%m-%d %H:%M:%S"), "git_commit": commit, "jobs": len(jobs), "runs": len(runs),
                "seeds": seeds, "wall_seconds": round(time.time() - t0, 1), "python": platform.python_version(),
                "platform": platform.platform(), "packages": {"numpy": numpy.__version__, "pandas": pd.__version__,
                "ortools": ortools.__version__, "scipy": scipy.__version__, "networkx": networkx.__version__}}
    (out / "run_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
