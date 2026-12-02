"""Constrained logistic risk model.

    r = sigmoid( b0 + bm*M + sum_k w_k D_k - sum_j u_j S_j ),   w_k >= 0, u_j >= 0

Fit with L-BFGS-B. The penalty is lam/2 * ||theta - prior||^2 over every coefficient except the
intercept, added to the SUM (not mean) of the log losses. The initial model is pulled towards the
Round 1 expert weights, the daily refits are pulled towards the initial model. That way a feature
that never showed up in the data keeps a sensible weight instead of collapsing to zero.

The output is a model score, NOT a calibrated real world probability.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

import numpy as np
import yaml
from scipy.optimize import minimize

from immunex.config import CONFIG_DIR
from immunex.intelligence.signals import FEATURES

# theta layout: [b0, bm, w_failed, w_overdue, w_dup, w_scan, u_verified, u_completed]
PARAM_NAMES = ["intercept", "missing_data", "failed_pick", "overdue_transfer", "duplicate_event",
               "incompatible_scan", "verified_count", "completed_movement"]


def _design(X: np.ndarray) -> np.ndarray:
    """Turn the 7 raw features into a design matrix matching theta (safe columns negated)."""
    X = np.atleast_2d(X)
    n = X.shape[0]
    return np.column_stack([np.ones(n), X[:, 6], X[:, 0], X[:, 1], X[:, 2], X[:, 3], -X[:, 4], -X[:, 5]])


def prior_theta() -> np.ndarray:
    p = yaml.safe_load((CONFIG_DIR / "risk_model.yaml").read_text())["prior"]
    return np.array([p[k] for k in PARAM_NAMES], dtype=float)


@dataclass
class RiskModel:
    theta: np.ndarray
    version: str = "prior"
    n_train: int = 0
    n_pos: int = 0
    danger_only: bool = False
    fitted_at: float = field(default_factory=time.time)
    history: list = field(default_factory=list)

    @classmethod
    def from_prior(cls, danger_only=False):
        th = prior_theta()
        if danger_only:
            th[6:] = 0.0
        return cls(theta=th, version="prior", danger_only=danger_only)

    def copy(self):
        return RiskModel(self.theta.copy(), self.version, self.n_train, self.n_pos, self.danger_only, self.fitted_at, list(self.history))

    def logit(self, X):
        return _design(X) @ self.theta

    def predict(self, X) -> np.ndarray:
        z = np.clip(self.logit(X), -30, 30)
        return 1.0 / (1.0 + np.exp(-z))

    def score(self, x) -> float:
        return float(self.predict(np.asarray(x)[None, :])[0])

    def contributions(self, x) -> dict:
        d = _design(np.asarray(x)[None, :])[0] * self.theta
        return {name: float(v) for name, v in zip(PARAM_NAMES, d)}

    def params(self) -> dict:
        return {k: float(v) for k, v in zip(PARAM_NAMES, self.theta)}

    def fit(self, X, y, prior=None, lam=1.0, version=None) -> "RiskModel":
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        A = _design(X)
        th0 = self.theta.copy() if prior is None else np.asarray(prior, dtype=float)
        mask = np.ones_like(th0)
        mask[0] = 0.0       # intercept is not penalised

        def f(th):
            z = np.clip(A @ th, -30, 30)
            # log(1+e^z) - y z, written stably
            loss = np.sum(np.logaddexp(0.0, z) - y * z)
            pen = 0.5 * lam * np.sum(mask * (th - th0) ** 2)
            p = 1.0 / (1.0 + np.exp(-z))
            g = A.T @ (p - y) + lam * mask * (th - th0)
            return loss + pen, g

        bounds = [(None, None), (None, None)] + [(0.0, None)] * 4
        bounds += [(0.0, 0.0)] * 2 if self.danger_only else [(0.0, None)] * 2
        start = np.clip(th0, [b[0] if b[0] is not None else -np.inf for b in bounds],
                        [b[1] if b[1] is not None else np.inf for b in bounds])
        res = minimize(f, start, jac=True, method="L-BFGS-B", bounds=bounds)
        m = RiskModel(res.x, version or self.version, int(len(y)), int(y.sum()), self.danger_only, time.time(), list(self.history))
        m.history.append({"version": m.version, "n_train": m.n_train, "n_pos": m.n_pos, "params": m.params()})
        return m

    def to_dict(self) -> dict:
        return {"version": self.version, "n_train": self.n_train, "n_pos": self.n_pos, "danger_only": self.danger_only,
                "fitted_at": self.fitted_at, "params": self.params(), "features": FEATURES}

    @classmethod
    def from_dict(cls, d) -> "RiskModel":
        th = np.array([d["params"][k] for k in PARAM_NAMES], dtype=float)
        return cls(th, d["version"], d["n_train"], d["n_pos"], d.get("danger_only", False), d.get("fitted_at", 0.0))

    def save(self, path):
        with open(path, "w") as fh:
            json.dump(self.to_dict(), fh, indent=2)

    @classmethod
    def load(cls, path) -> "RiskModel":
        with open(path) as fh:
            return cls.from_dict(json.load(fh))
