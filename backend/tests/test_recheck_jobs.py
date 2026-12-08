"""Recheck orchestration: supersession, running guards and candidate triage."""
import pytest

from core.errors import DomainError
from domain import recheck_jobs, tasks
from domain.contracts import RecheckInput
from tests.fake_db import FakeConn

IN_RANGE = [139.5, 140.5, 141.5, 142.5, 143.5, 144.5]
ONE_SOFT = [131.5, 140.5, 141.5, 142.5, 143.5, 144.5]


def build(lot="LOT-A", levels=IN_RANGE, match="MATCH-NEXT"):
    conn = FakeConn()
    conn.add_lot(lot)
    conn.add_match(match)
    conn.add_observations(lot, levels)
    return conn


def schedule_and_run(conn, lot, match="MATCH-NEXT"):
    body = RecheckInput(lot=lot, match=match)
    scheduled = recheck_jobs.schedule(conn, body)
    job = conn.jobs[-1]
    outcome = recheck_jobs.run_recheck(conn, job["payload"], job["id"])
    return scheduled, outcome


def test_successful_recheck_writes_qualification_and_per_can_rows():
    conn = build()
    _, outcome = schedule_and_run(conn, "LOT-A")
    assert outcome["decision"] == "qualified"
    assert len(conn.can_results) == 6
    assert conn.qualifications[-1]["decision"] == "qualified"
    assert all(r["status"] == "pass" for r in conn.can_results)


def test_running_recheck_revokes_old_qualification_and_blocks_issuing():
    conn = build()
    schedule_and_run(conn, "LOT-A")
    # A second recheck starts: the prior qualified row must be superseded immediately.
    body = RecheckInput(lot="LOT-A", match="MATCH-NEXT")
    recheck_jobs.schedule(conn, body)
    assert conn.qualifications[-1]["decision"] == "superseded"
    with pytest.raises(DomainError, match="recheck is running"):
        recheck_jobs.verify_qualification(conn, "MATCH-NEXT", "LOT-A")
    # Legacy GP issuing path is blocked by the same running guard.
    from domain import qualification_jobs
    with pytest.raises(DomainError, match="recheck is running"):
        qualification_jobs.verify_job(conn, 999, "MATCH-NEXT", "LOT-A")


def test_recomputation_keeps_history_and_new_qualification_replaces_old():
    conn = build()
    schedule_and_run(conn, "LOT-A")
    first_id = conn.qualifications[-1]["id"]
    schedule_and_run(conn, "LOT-A")
    assert len(conn.qualifications) == 2
    assert conn.qualifications[0]["id"] == first_id
    assert conn.qualifications[0]["decision"] == "superseded"
    assert conn.qualifications[-1]["decision"] == "qualified"
    assert len(conn.rechecks) == 2 and len(conn.can_results) == 12


def test_hold_qualification_does_not_issue_cans():
    conn = build(levels=ONE_SOFT[:4] + [132.0, 133.0])  # only four in range
    _, outcome = schedule_and_run(conn, "LOT-A")
    assert outcome["decision"] == "hold"
    with pytest.raises(DomainError, match="did not qualify"):
        recheck_jobs.verify_qualification(conn, "MATCH-NEXT", "LOT-A")


def test_five_of_six_qualifies_and_soft_can_keeps_low_interval():
    conn = build(levels=ONE_SOFT)
    _, outcome = schedule_and_run(conn, "LOT-A")
    assert outcome["passing_cans"] == 5
    assert outcome["decision"] == "qualified"
    soft = next(c for c in conn.can_results if c["status"] != "pass")
    assert soft["upper_cm"] < 135.0
    # The qualified row then unlocks issuing.
    row = recheck_jobs.verify_qualification(conn, "MATCH-NEXT", "LOT-A")
    assert row["decision"] == "qualified"


def test_changed_evidence_after_recheck_blocks_issuing():
    conn = build()
    schedule_and_run(conn, "LOT-A")
    conn.observations.append({
        "sample_can": conn.observations[0]["sample_can"], "open_minutes": 90,
        "humidity_pct": 45, "rebound_cm": 140.0, "test_ref": "NEW-1", "drop_height_cm": 254,
    })
    # New reading collides on PK only if identical; use a fresh can grid point instead.
    conn.observations[-1]["open_minutes"] = 100
    with pytest.raises(DomainError, match="evidence changed"):
        recheck_jobs.verify_qualification(conn, "MATCH-NEXT", "LOT-A")


def test_standalone_recheck_records_no_qualification():
    conn = build(match="MATCH-NEXT")
    body = RecheckInput(lot="LOT-A", target_open_minutes=60, target_humidity_pct=55)
    scheduled = recheck_jobs.schedule(conn, body)
    outcome = recheck_jobs.run_recheck(conn, conn.jobs[-1]["payload"], conn.jobs[-1]["id"])
    assert scheduled["recheck"]["match_code"] is None
    assert outcome["qualification_id"] is None
    assert conn.qualifications == []


def test_surface_mismatch_rejected():
    conn = build()
    conn.matches["MATCH-NEXT"]["surface"] = "clay"
    with pytest.raises(DomainError, match="different court surface"):
        recheck_jobs.schedule(conn, RecheckInput(lot="LOT-A", match="MATCH-NEXT"))


def test_candidates_rank_on_hand_rechecked_lot_first_and_flag_transfer():
    conn = FakeConn()
    conn.add_match("MATCH-NEXT")
    for lot, levels, stock in (
        ("LOT-ON", IN_RANGE, True),
        ("LOT-NEIGH", IN_RANGE, False),
    ):
        conn.add_lot(lot)
        conn.add_observations(lot, levels)
        if stock:
            conn.add_stock_can("CAN-X", lot)
        standalone(conn, lot)
    items = recheck_jobs.candidates(conn, "hard", transfer_minutes=120, deadline_minutes=90)
    codes = [i["lot"] for i in items]
    assert codes[0] == "LOT-ON"
    neighbour = next(i for i in items if i["lot"] == "LOT-NEIGH")
    assert neighbour["on_hand"] is False
    assert neighbour["feasible_before_deadline"] is False
    on_hand = next(i for i in items if i["lot"] == "LOT-ON")
    assert on_hand["feasible_before_deadline"] is True and on_hand["fully_rechecked"] is True


def standalone(conn, lot):
    body = RecheckInput(lot=lot, target_open_minutes=60, target_humidity_pct=55)
    recheck_jobs.schedule(conn, body)
    recheck_jobs.run_recheck(conn, conn.jobs[-1]["payload"], conn.jobs[-1]["id"])


def test_legacy_gp_path_still_enforces_its_job_when_no_recheck_exists():
    from domain import qualification_jobs
    conn = build()
    with pytest.raises(DomainError, match="Finish a bounce qualification"):
        qualification_jobs.verify_job(conn, 999, "MATCH-NEXT", "LOT-A")


def test_failed_recheck_marks_row_failed_and_creates_no_qualification():
    conn = build()
    recheck_jobs.schedule(conn, RecheckInput(lot="LOT-A", match="MATCH-NEXT"))
    conn.observations.clear()  # nothing to fit
    with pytest.raises(DomainError, match="Recheck needs drop-test readings"):
        recheck_jobs.run_recheck(conn, conn.jobs[-1]["payload"], conn.jobs[-1]["id"])
    assert conn.rechecks[-1]["status"] == "failed"
    assert conn.qualifications == []


def test_worker_dispatch_resolves_exact_recheck_row_by_job_id():
    conn = build()
    recheck_jobs.schedule(conn, RecheckInput(lot="LOT-A", match="MATCH-NEXT"))
    first_job = conn.jobs[-1]
    # A second queued recheck for the same pair must not steal the first job's row.
    recheck_jobs.schedule(conn, RecheckInput(lot="LOT-A", match="MATCH-NEXT"))
    second_job = conn.jobs[-1]
    outcome = tasks.run(conn, recheck_jobs.RECHECK_KIND, first_job["payload"], first_job["id"])
    assert outcome["job_id"] == first_job["id"]
    assert next(r for r in conn.rechecks if r["job_id"] == first_job["id"])["status"] == "succeeded"
    assert next(r for r in conn.rechecks if r["job_id"] == second_job["id"])["status"] == "running"
    with pytest.raises(DomainError, match="No running recheck"):
        tasks.run(conn, recheck_jobs.RECHECK_KIND, first_job["payload"], 999999)

def test_qualification_readout_includes_evidence_and_issued_cans():
    conn = build()
    schedule_and_run(conn, "LOT-A")
    conn.add_stock_can("CAN-301", "LOT-A")
    conn.allocations.append({"match_code": "MATCH-NEXT", "can_code": "CAN-301",
                             "prediction_job": 1, "lot": "LOT-A"})
    readout = recheck_jobs.qualification_readout(conn, "MATCH-NEXT")
    assert len(readout) == 1
    assert len(readout[0]["can_evidence"]) == 6
    assert readout[0]["issued_cans"][0]["can_code"] == "CAN-301"
