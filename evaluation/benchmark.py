"""Runs one (dataset, scenario, seed) job: builds the schedule once, then replays it for every policy."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

from immunex import types as T
from immunex.config import ROOT, config_hash, load_config
from immunex.engine import Engine
from immunex.intelligence.risk_model import RiskModel
from immunex.simulator.event_generator import build_schedule
from immunex.simulator.layout import load_profile
from evaluation.baselines import make_policy
from evaluation.metrics import Evaluator

MODELS = ROOT / "models"
SCENARIOS = {"low": ["low"], "normal": ["normal"], "high": ["high"], "stress": ["stress"], "nature_lens": ["nature_lens"]}
DATASETS = {"synthetic": [], "footwear": ["footwear"]}


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "uncommitted"


def load_models():
    full = MODELS / "risk_model_v1.json"
    dang = MODELS / "risk_model_v1_danger_only.json"
    m = RiskModel.load(full) if full.exists() else RiskModel.from_prior()
    d = RiskModel.load(dang) if dang.exists() else RiskModel.from_prior(danger_only=True)
    return m, d


def scenario_config(dataset: str, scenario: str, overrides=None) -> dict:
    return load_config(*(DATASETS[dataset] + SCENARIOS[scenario]), overrides=overrides)


def run_policy(profile, schedule, cfg, policy_name, seed, models=None):
    full, dang = models or load_models()
    pol = make_policy(policy_name, cfg)
    model = dang if not pol.flags.get("safe_signals", True) else full
    eng = Engine(profile, schedule, cfg, model, flags=pol.flags)
    ev = Evaluator(eng)
    days = cfg["simulation"]["days"]
    hour = cfg["audit"]["hour"]
    t0 = time.perf_counter()
    for day in range(days):
        tau = day * T.MIN_PER_DAY + hour * 60
        eng.advance_to(tau)
        ev.sync_faults(tau)
        eng.begin_audit(day, compute_risk=pol.adaptive)
        pol.audit(eng, day, seed)
        ev.after_audit(tau)
        if pol.adaptive:
            eng.refit(version=f"{policy_name}-d{day + 1:02d}")
        end = (day + 1) * T.MIN_PER_DAY - 1
        eng.advance_to(end)
        ev.sync_faults(end)
        ev.snapshot(day)
    s = ev.summary()
    s["wall_s"] = time.perf_counter() - t0
    return s, ev.daily, eng


def run_job(job: dict):
    """job = {dataset, scenario, seed, policies, tag}"""
    cfg = scenario_config(job["dataset"], job["scenario"])
    seed = int(job["seed"])
    profile = load_profile(cfg, seed)
    schedule = build_schedule(profile, cfg, seed)
    models = load_models()
    commit = job.get("commit") or git_commit()
    rows, daily = [], []
    for pol in job["policies"]:
        s, d, _ = run_policy(profile, schedule, cfg, pol, seed, models)
        base = {"run_id": f"{job['dataset']}-{job['scenario']}-s{seed}-{pol}", "experiment": job.get("tag", "main"),
                "dataset_id": "footwear_warehouse_v1+synthetic_ops" if job["dataset"] == "footwear" else "immunex_synthetic_v1",
                "scenario": job["scenario"], "seed": seed, "policy": pol, "configuration_hash": config_hash(cfg),
                "git_commit": commit, "fault_rate": cfg["faults"]["rate"],
                "attempted_transactions": schedule.stats.get("attempted", 0),
                "eligible_transactions": schedule.stats.get("eligible", 0),
                "injected_faults": schedule.stats.get("injected_faults", 0),
                "tracked_records": len(schedule.universe)}
        base.update(s)
        rows.append(base)
        for r in d:
            daily.append({"run_id": base["run_id"], "experiment": base["experiment"], "dataset": job["dataset"],
                          "scenario": job["scenario"], "seed": seed, "policy": pol, **r})
    return rows, daily
