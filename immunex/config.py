"""Config loading. Every yaml in config/ is merged on top of warehouse.yaml (the base)."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(*names, overrides: dict | None = None) -> dict:
    """load_config("normal") -> warehouse.yaml merged with normal.yaml (+ overrides)."""
    cfg = yaml.safe_load((CONFIG_DIR / "warehouse.yaml").read_text())
    for n in names:
        p = Path(n)
        if not p.suffix:
            p = CONFIG_DIR / f"{n}.yaml"
        cfg = _merge(cfg, yaml.safe_load(p.read_text()) or {})
    if overrides:
        cfg = _merge(cfg, overrides)
    return cfg


def config_hash(cfg: dict) -> str:
    blob = json.dumps(cfg, sort_keys=True, default=str).encode()
    return hashlib.sha1(blob).hexdigest()[:10]
