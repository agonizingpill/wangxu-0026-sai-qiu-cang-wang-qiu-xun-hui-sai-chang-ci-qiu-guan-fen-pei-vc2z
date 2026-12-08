"""Estimate pressurized-ball rebound with a bounded Gaussian-process regression."""
from hashlib import sha256
import json

import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, WhiteKernel
from sklearn.preprocessing import StandardScaler

from core.errors import DomainError

MINIMUM_CM = 135.0
MAXIMUM_CM = 151.0


def evidence_sha(readings):
    return sha256(json.dumps(readings, sort_keys=True, default=str).encode()).hexdigest()


def simulate(readings, target_minutes, humidity):
    samples = {item["sample_can"] for item in readings}
    if len(readings) < 12 or len(samples) < 3:
        raise DomainError(409, "Bounce model needs 12 observations across at least three sacrificial cans")
    measures = np.array([[item["open_minutes"], item["humidity_pct"]] for item in readings], dtype=float)
    target = np.array([[target_minutes, humidity]], dtype=float)
    if np.any(target[0] < measures.min(axis=0)) or np.any(target[0] > measures.max(axis=0)):
        raise DomainError(409, "Match humidity or opening duration lies outside this lot's bounce experiments")
    observed = np.array([float(item["rebound_cm"]) for item in readings])
    scaler = StandardScaler().fit(measures)
    standardized = scaler.transform(measures)
    if np.linalg.matrix_rank(standardized) != 2:
        raise DomainError(409, "Bounce experiments must independently vary humidity and opening time")
    kernel = RBF(length_scale=[1.2, 1.4], length_scale_bounds="fixed") + WhiteKernel(
        noise_level=0.018, noise_level_bounds="fixed",
    )
    process = GaussianProcessRegressor(kernel=kernel, optimizer=None, normalize_y=True).fit(standardized, observed)
    mean, std = process.predict(scaler.transform(target), return_std=True)
    estimate, deviation = float(mean[0]), float(std[0])
    lower, upper = estimate - 1.96 * deviation, estimate + 1.96 * deviation
    return {
        "method": "gaussian_process_regression",
        "observations": len(readings), "sample_cans": len(samples),
        "mean_rebound_cm": round(estimate, 4), "std_cm": round(deviation, 4),
        "modeled_interval_cm": [round(lower, 4), round(upper, 4)],
        "decision": "qualified" if MINIMUM_CM <= lower and upper <= MAXIMUM_CM else "hold",
        "training_sha256": evidence_sha(readings),
    }
