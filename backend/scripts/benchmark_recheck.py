"""Benchmark the can-by-can recheck at the required scale.

Generates 600 drop readings across 40 retained cans, runs the production
recheck_lot function repeatedly, and fails unless the p95 runtime is under
4 seconds and peak memory stays below 512 MiB.  It also asserts that the
per-can models keep a deliberately soft can and a deliberately firm can at
their own levels instead of pulling both toward the lot mean.
"""
import resource
import sys
import time

import numpy as np

from domain.can_recheck import recheck_lot

READINGS = 600
CANS = 40
RUNTIME_BUDGET_SECONDS = 4.0
MEMORY_BUDGET_MIB = 512.0
RUNS = 9
AGES = (15, 60, 120)
HUMIDITIES = (35, 55, 75)


def synthetic_readings():
    rng = np.random.default_rng(20261208)
    rows, per_can = [], READINGS // CANS
    for can_index in range(CANS):
        # Span soft and firm cans so shrinkage would be visible if it came back.
        baseline = 134.0 + (can_index % 17) * 1.05
        label = f"LAB-BM-{can_index + 1:02d}"
        grid = [(age, rh) for age in AGES for rh in HUMIDITIES]
        for i in range(per_can):
            age, rh = grid[i % len(grid)]
            rows.append({
                "sample_can": label,
                "open_minutes": age,
                "humidity_pct": rh,
                "rebound_cm": round(
                    baseline - .035 * age - .018 * (rh - 50) + rng.normal(0, .22), 2,
                ),
                "test_ref": f"{label}-{i + 1:02d}",
                "drop_height_cm": 254,
            })
    return rows


def main():
    readings = synthetic_readings()
    assert len(readings) == READINGS
    assert len({r["sample_can"] for r in readings}) == CANS

    durations = []
    outcome = None
    for _ in range(RUNS):
        start = time.perf_counter()
        outcome = recheck_lot(readings, 60, 55)
        durations.append(time.perf_counter() - start)
    durations.sort()
    p95 = durations[min(RUNS - 1, int(round(0.95 * (RUNS - 1))))]
    peak_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    by_can = {c["sample_can"]: c for c in outcome["cans"]}
    soft = by_can["LAB-BM-01"]["mean_rebound_cm"]
    firm = by_can["LAB-BM-17"]["mean_rebound_cm"]
    assert firm > soft + 12.0, f"per-can levels collapsed toward the mean: {soft} vs {firm}"

    print(f"readings={READINGS} cans={CANS} runs={RUNS}")
    print(f"runtime seconds min={durations[0]:.3f} p95={p95:.3f} max={durations[-1]:.3f} "
          f"budget={RUNTIME_BUDGET_SECONDS}")
    print(f"peak rss={peak_mib:.1f} MiB budget={MEMORY_BUDGET_MIB} MiB")
    print(f"soft can mean={soft} firm can mean={firm} (no pull toward the middle)")
    ok = p95 < RUNTIME_BUDGET_SECONDS and peak_mib < MEMORY_BUDGET_MIB
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
