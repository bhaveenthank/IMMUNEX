"""Fit the initial risk model on development seeds 0-9 (normal synthetic scenario).

Training data = random audit counts only (features just before the count, label = was the record
wrong). Random counts avoid the selection bias you would get from training on our own picks.
Writes models/risk_model_v1.json and models/risk_model_v1_danger_only.json (for the ablation).

    python scripts/train_risk_model.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.benchmark import MODELS, run_policy, scenario_config  # noqa: E402
from immunex.intelligence.risk_model import RiskModel  # noqa: E402
from immunex.simulator.event_generator import build_schedule  # noqa: E402
from immunex.simulator.layout import load_profile  # noqa: E402

DEV_SEEDS = list(range(10))


def collect():
    X, y = [], []
    cfg = scenario_config("synthetic", "normal")
    prior = RiskModel.from_prior()
    for seed in DEV_SEEDS:
        profile = load_profile(cfg, seed)
        sched = build_schedule(profile, cfg, seed)
        _, _, eng = run_policy(profile, sched, cfg, "random", seed, models=(prior, RiskModel.from_prior(danger_only=True)))
        X += eng.samples_X
        y += eng.samples_y
    return np.array(X), np.array(y), cfg


def main():
    X, y, cfg = collect()
    lam = cfg["risk"]["l2_lambda"]
    MODELS.mkdir(exist_ok=True)
    full = RiskModel.from_prior().fit(X, y, lam=lam, version="v1-dev-seeds-0-9")
    full.save(MODELS / "risk_model_v1.json")
    dang = RiskModel.from_prior(danger_only=True).fit(X, y, lam=lam, version="v1-danger-only-dev-seeds-0-9")
    dang.save(MODELS / "risk_model_v1_danger_only.json")
    nz = (X[:, :6] > 0).sum(axis=0).tolist()
    info = {"n_samples": int(len(y)), "n_positive": int(y.sum()), "positive_rate": float(y.mean()),
            "nonzero_feature_counts": dict(zip(["failed_pick", "overdue_transfer", "duplicate_event", "incompatible_scan",
                                                "verified_count", "completed_movement"], nz)),
            "full_model": full.params(), "danger_only_model": dang.params(), "dev_seeds": DEV_SEEDS}
    (MODELS / "training_summary.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
