"""Record court sessions and qualify lots under their scheduled match conditions."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import bounce_lab, match_calendar, qualification_jobs, warehouse
from domain.contracts import AnalysisInput, BounceInput, MatchInput

router = APIRouter(tags=["场次日历与弹跳实验"])


@router.post("/matches", status_code=201)
def new_match(body: MatchInput, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return match_calendar.register(conn, body)


@router.post("/bounce-observations", status_code=201)
def lab(body: BounceInput, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return bounce_lab.register(conn, body)


@router.get("/ball-lots/{lot}/bounce-observations")
def observations(lot: str, _actor=Depends(allow())):
    with transaction() as conn:
        warehouse.lot(conn, lot)
        return {"observations": bounce_lab.lot_observations(conn, lot)}


@router.post("/matches/{code}/lot-qualifications", status_code=202)
def qualify(code: str, body: AnalysisInput, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return qualification_jobs.schedule(conn, code, body.lot)
