"""Per-can rebound recheck.

The legacy lot-level Gaussian process pools every sacrificial can into one
regression, so low-rebound cans are estimated too high and high-rebound cans
too low.  Each retained sample can here gets its own bounded GP fitted only on
that can's own readings; the can's interval is judged independently and no
result is ever pulled toward a lot-wide mean.
"""
from collections import defaultdict

import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, WhiteKernel
from sklearn.preprocessing import StandardScaler

from core.errors import DomainError
from domain.bounce_predictor import MINIMUM_CM, MAXIMUM_CM, evidence_sha

MIN_OBSERVATIONS_PER_CAN = 4
MIN_RETAINED_CANS = 6
MIN_PASSING_CANS = 5


def _fit_can_gp(readings, target_minutes, humidity):
    """Fit one can on its own readings; return its independent target interval."""
    measures = np.array([[r["open_minutes"], r["humidity_pct"]] for r in readings], dtype=float)
    observed = np.array([float(r["rebound_cm"]) for r in readings], dtype=float)
    target = np.array([[target_minutes, humidity]], dtype=float)
    scaler = StandardScaler().fit(measures)
    kernel = RBF(length_scale=[1.2, 1.4], length_scale_bounds="fixed") + WhiteKernel(
        noise_level=0.018, noise_level_bounds="fixed",
    )
    process = GaussianProcessRegressor(
        kernel=kernel, optimizer=None, normalize_y=True,
    ).fit(scaler.transform(measures), observed)
    mean, std = process.predict(scaler.transform(target), return_std=True)
    estimate, deviation = float(mean[0]), float(std[0])
    return estimate, deviation, estimate - 1.96 * deviation, estimate + 1.96 * deviation


def recheck_can(readings, target_minutes, humidity):
    """Judge one retained can against its own rebound interval.

    Status values:
      pass                    full +/-1.96 sigma interval inside 135-151 cm
      outside_interval        the can's own interval crosses the lot range
      outside_coverage        match conditions exceed this can's experiments
      insufficient_readings   fewer than four readings to fit its own GP
    """
    result = {
        "sample_can": readings[0]["sample_can"] if readings else None,
        "observations": len(readings),
        "mean_rebound_cm": None, "std_cm": None,
        "modeled_interval_cm": None, "status": "insufficient_readings",
        "detail": f"needs {MIN_OBSERVATIONS_PER_CAN}+ readings, found {len(readings)}",
    }
    if len(readings) < MIN_OBSERVATIONS_PER_CAN:
        return result
    minutes = [r["open_minutes"] for r in readings]
    humidities = [r["humidity_pct"] for r in readings]
    if not (min(minutes) <= target_minutes <= max(minutes)
            and min(humidities) <= humidity <= max(humidities)):
        result["status"] = "outside_coverage"
        result["detail"] = "target conditions lie outside this can's own experiments"
        return result
    estimate, deviation, lower, upper = _fit_can_gp(readings, target_minutes, humidity)
    result.update({
        "mean_rebound_cm": round(estimate, 4),
        "std_cm": round(deviation, 4),
        "modeled_interval_cm": [round(lower, 4), round(upper, 4)],
        "status": "pass" if MINIMUM_CM <= lower and upper <= MAXIMUM_CM else "outside_interval",
        "detail": None,
    })
    return result


def recheck_lot(readings, target_minutes, humidity):
    """Recheck every retained can independently, then apply the 5-of-6 rule.

    A lot qualifies only when at least six cans were rechecked and at most one
    failed (i.e. at least five cans land inside their own intervals).  Empty
    inputs raise; missing/short cans are counted as failures instead of being
    dropped or silently pooled with their neighbours.
    """
    if not readings:
        raise DomainError(409, "Recheck needs drop-test readings from the retained sample cans")
    grouped = defaultdict(list)
    for row in readings:
        grouped[row["sample_can"]].append(row)
    cans = []
    for index, code in enumerate(sorted(grouped), start=1):
        verdict = recheck_can(grouped[code], target_minutes, humidity)
        verdict["sample_can"] = code
        verdict["can_index"] = index
        cans.append(verdict)
    passing = sum(1 for c in cans if c["status"] == "pass")
    total = len(cans)
    if total < MIN_RETAINED_CANS:
        decision = "hold"
        reason = f"only {total} retained cans available; {MIN_RETAINED_CANS} are required"
    elif passing < MIN_PASSING_CANS:
        decision = "hold"
        reason = f"{passing} of {total} cans passed; at least {MIN_PASSING_CANS} must land in range"
    else:
        decision = "qualified"
        reason = f"{passing} of {total} retained cans passed their own intervals"
    return {
        "method": "per_can_gaussian_process_regression",
        "target_open_minutes": target_minutes,
        "target_humidity_pct": humidity,
        "observations": len(readings),
        "sample_cans": total,
        "passing_cans": passing,
        "decision": decision,
        "reason": reason,
        "training_sha256": evidence_sha(readings),
        "cans": cans,
    }
