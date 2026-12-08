"""Per-can recheck jobs, candidate lot triage and per-match qualification readout."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain import recheck_jobs
from domain.contracts import RecheckInput, Surface

router = APIRouter(tags=["逐罐复核与候选批"])


@router.post("/lot-rechecks", status_code=202)
def recheck(body: RecheckInput, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return recheck_jobs.schedule(conn, body)


@router.get("/ball-lots/{lot}/rechecks")
def recheck_history(lot: str, _actor=Depends(allow())):
    with transaction() as conn:
        return {"lot": lot, "rechecks": recheck_jobs.recheck_history(conn, lot)}


@router.get("/matches/{code}/lot-qualifications")
def qualification_readout(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return {"match": code, "qualifications": recheck_jobs.qualification_readout(conn, code)}


@router.get("/candidate-lots")
def candidate_lots(
    surface: Surface,
    transfer_minutes: int = Query(120, ge=1, le=600),
    deadline_minutes: int = Query(90, ge=1, le=600),
    _actor=Depends(allow()),
):
    with transaction() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return {
            "surface": surface,
            "transfer_minutes": transfer_minutes,
            "deadline_minutes": deadline_minutes,
            "candidates": recheck_jobs.candidates(conn, surface, transfer_minutes, deadline_minutes),
        }
