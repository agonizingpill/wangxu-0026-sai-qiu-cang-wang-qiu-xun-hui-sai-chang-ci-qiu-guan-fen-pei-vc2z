"""Fit same-lot bounce results against the intended court and match conditions."""
from core.errors import DomainError
from core.jobs import enqueue
from domain.bounce_lab import lot_observations
from domain.bounce_predictor import evidence_sha, simulate
from domain.match_calendar import get
from domain import recheck_jobs
from domain.warehouse import lot


def conditions(conn, code, lot_code):
    match, stock_lot = get(conn, code), lot(conn, lot_code)
    if match["surface"] != stock_lot["surface"]:
        raise DomainError(409, "Ball lot is rated for a different court surface")
    return match


def schedule(conn, code, lot_code):
    conditions(conn, code, lot_code)
    return enqueue(conn, "qualify_match_lot", {"match": code, "lot": lot_code})


def assess(conn, code, lot_code):
    match = conditions(conn, code, lot_code)
    outcome = simulate(lot_observations(conn, lot_code), match["planned_open_minutes"], match["humidity_pct"])
    return {"match": code, "lot": lot_code, "target_open_minutes": match["planned_open_minutes"],
            "target_humidity_pct": match["humidity_pct"], **outcome}


def verify_job(conn, job_id, match, lot_code):
    # A concurrent per-can recheck freezes can issuing on the legacy flow too.
    recheck_jobs.ensure_no_running_recheck(conn, match, lot_code)
    job = conn.execute("SELECT kind,status,result FROM jobs WHERE id=%s", (job_id,)).fetchone()
    if not job or job["kind"] != "qualify_match_lot" or job["status"] != "succeeded":
        raise DomainError(409, "Finish a bounce qualification before issuing a match can")
    result = job["result"]
    if (result["match"], result["lot"], result["decision"]) != (match, lot_code, "qualified"):
        raise DomainError(409, "Bounce qualification must pass for this exact match and lot")
    lot(conn, lot_code, lock=True)
    if result["training_sha256"] != evidence_sha(lot_observations(conn, lot_code)):
        raise DomainError(409, "Bounce evidence changed since qualification; repeat the lot assessment")
