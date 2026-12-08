"""Tests for the shrinkage-free per-can recheck math."""
import pytest

from core.errors import DomainError
from domain.can_recheck import (
    MIN_OBSERVATIONS_PER_CAN,
    MIN_PASSING_CANS,
    MIN_RETAINED_CANS,
    recheck_can,
    recheck_lot,
)

AGES = (15, 60, 120)
HUMIDITIES = (35, 55, 75)


def readings_for(can, baseline, noise=0.0):
    rows = []
    for age in AGES:
        for rh in HUMIDITIES:
            rows.append({
                "sample_can": can, "open_minutes": age, "humidity_pct": rh,
                "rebound_cm": round(baseline - .035 * age - .018 * (rh - 50) + noise, 2),
                "test_ref": f"{can}-{age}-{rh}", "drop_height_cm": 254,
            })
    return rows


def lot_with_levels(levels):
    rows = []
    for index, baseline in enumerate(levels, start=1):
        rows.extend(readings_for(f"LAB-T-{index}", baseline))
    return rows


def test_low_and_high_cans_keep_their_own_levels():
    # Three cans far apart: a pooled model would shrink all three to ~140.
    readings = lot_with_levels([132.0, 143.0, 154.0])
    outcome = recheck_lot(readings, 60, 55)
    means = {c["sample_can"]: c["mean_rebound_cm"] for c in outcome["cans"]}
    assert means["LAB-T-1"] < 132.5
    assert 139.5 < means["LAB-T-2"] < 142.5
    assert means["LAB-T-3"] > 151.0
    assert means["LAB-T-3"] - means["LAB-T-1"] > 19.0


def test_pass_requires_full_interval_inside_135_151():
    verdict = recheck_can(readings_for("LAB-X", 143.0), 60, 55)
    assert verdict["status"] == "pass"
    low, high = verdict["modeled_interval_cm"]
    assert low >= 135.0 and high <= 151.0

    firm = recheck_can(readings_for("LAB-Y", 154.0), 60, 55)
    assert firm["status"] == "outside_interval"
    soft = recheck_can(readings_for("LAB-Z", 132.0), 60, 55)
    assert soft["status"] == "outside_interval"


def test_five_of_six_rule_passes_with_one_bad_can():
    # One soft can (~131) plus five in-range cans.
    readings = lot_with_levels([131.5, 140.0, 141.0, 142.0, 143.0, 144.0])
    outcome = recheck_lot(readings, 60, 55)
    assert outcome["sample_cans"] == MIN_RETAINED_CANS
    assert outcome["passing_cans"] == MIN_PASSING_CANS
    assert outcome["decision"] == "qualified"
    statuses = {c["sample_can"]: c["status"] for c in outcome["cans"]}
    assert statuses["LAB-T-1"] == "outside_interval"


def test_two_bad_cans_hold_the_lot_without_pooling_them_inward():
    readings = lot_with_levels([131.0, 132.0, 140.0, 141.0, 142.0, 143.0])
    outcome = recheck_lot(readings, 60, 55)
    assert outcome["passing_cans"] == 4
    assert outcome["decision"] == "hold"
    # The soft cans are reported at their own low level, not dragged to the mean.
    soft_means = [c["mean_rebound_cm"] for c in outcome["cans"][:2]]
    assert all(mean < 132.5 for mean in soft_means)


def test_target_outside_a_cans_own_coverage_is_a_failure_status():
    verdict = recheck_can(readings_for("LAB-C", 143.0), 150, 55)
    assert verdict["status"] == "outside_coverage"


def test_short_can_is_counted_as_failure_not_dropped():
    readings = lot_with_levels([141.0, 142.0, 143.0, 144.0, 145.0, 146.0])
    short = [dict(r) for r in readings if r["sample_can"] == "LAB-T-2"][:MIN_OBSERVATIONS_PER_CAN - 1]
    readings = [r for r in readings if r["sample_can"] != "LAB-T-2"] + short
    outcome = recheck_lot(readings, 60, 55)
    target = next(c for c in outcome["cans"] if c["sample_can"] == "LAB-T-2")
    assert target["status"] == "insufficient_readings"
    assert outcome["sample_cans"] == 6
    # Exactly five passes still meets the 5-of-6 rule.
    assert outcome["passing_cans"] == 5
    assert outcome["decision"] == "qualified"

    # A second short can drops passes below five; nothing is silently excluded.
    short_another = [dict(r) for r in readings if r["sample_can"] == "LAB-T-3"][:MIN_OBSERVATIONS_PER_CAN - 1]
    readings = [r for r in readings if r["sample_can"] != "LAB-T-3"] + short_another
    outcome = recheck_lot(readings, 60, 55)
    assert outcome["passing_cans"] == 4
    assert outcome["decision"] == "hold"


def test_fewer_than_six_retained_cans_holds():
    outcome = recheck_lot(lot_with_levels([141.0] * 5), 60, 55)
    assert outcome["sample_cans"] == 5
    assert outcome["decision"] == "hold"


def test_empty_input_raises():
    with pytest.raises(DomainError):
        recheck_lot([], 60, 55)


def test_decision_payload_carries_per_can_evidence_and_sha():
    outcome = recheck_lot(lot_with_levels([141.0] * 6), 60, 55)
    assert len(outcome["cans"]) == 6
    assert all(c["can_index"] == i for i, c in enumerate(outcome["cans"], start=1))
    assert len(outcome["training_sha256"]) == 64
    assert outcome["method"] == "per_can_gaussian_process_regression"
