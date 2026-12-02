import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from immunex.config import load_config  # noqa: E402
from immunex.engine import Engine  # noqa: E402
from immunex.intelligence.risk_model import RiskModel  # noqa: E402
from immunex.simulator.event_generator import Schedule  # noqa: E402
from immunex.simulator.layout import Bin, WarehouseProfile  # noqa: E402


def tiny_profile():
    bins = {}
    for b, z, lv in [("A11", "A", 1), ("A12", "A", 1), ("A13", "A", 1), ("B07", "B", 1), ("B08", "B", 1),
                     ("C04", "C", 2), ("D02", "D", 1), ("E05", "E", 1)]:
        bins[b] = Bin(b, z, z + "-1", int(b[1:]), lv, float(b[1:]), 0.0)
    adjacency = {"A11": ["A12"], "A12": ["A11", "A13"], "A13": ["A12"], "B07": ["B08"], "B08": ["B07"]}
    skus = ["P001", "P002", "P003"]
    initial = {("P001", "A12"): 60, ("P001", "B08"): 20, ("P002", "C04"): 30, ("P003", "D02"): 15}
    hourly = np.zeros(24)
    hourly[6:22] = 1
    return WarehouseProfile("tiny", bins, adjacency, skus, {"P001": "A", "P002": "C", "P003": "D"},
                            np.ones(3) / 3, initial, np.array([1]), np.array([1.0]), (5, 5), (1, 1), hourly / hourly.sum())


def empty_schedule(profile, cfg):
    return Schedule(profile.name, 0, dict(profile.initial), [], [], [], [], {}, set(profile.initial), {}, cfg)


@pytest.fixture
def cfg():
    return load_config("normal")


@pytest.fixture
def tiny():
    return tiny_profile()


@pytest.fixture
def engine(cfg, tiny):
    eng = Engine(tiny, empty_schedule(tiny, cfg), cfg, RiskModel.from_prior())
    eng.advance_to(9 * 60)       # 09:00 day 1
    return eng
