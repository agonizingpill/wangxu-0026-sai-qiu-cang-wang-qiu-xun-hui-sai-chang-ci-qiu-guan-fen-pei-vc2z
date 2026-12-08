"""Issue each set's cans, verify openings and trace replacement incidents."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import allocations, ball_changes, match_calendar, opening_witness
from domain.contracts import AllocationInput, IncidentInput, OpeningInput

router = APIRouter(tags=["逐盘领罐与场内换球"])


@router.get("/matches/{code}/consumption")
def consumption(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        match = match_calendar.get(conn, code)
        rows = conn.execute(
            """
            SELECT a.*, w.opened_at,w.umpire_ref,i.incident_ref,i.reason
            FROM can_allocations a LEFT JOIN opening_witnesses w ON w.allocation_id=a.id
            LEFT JOIN replacement_incidents i ON i.allocation_id=a.id
            WHERE a.match_code=%s ORDER BY a.set_number,a.id
            """, (code,),
        ).fetchall()
        return {"match": match, "consumption": rows}


@router.post("/matches/{code}/sets/{set_number}/cans", status_code=201)
def issue(code: str, set_number: int, body: AllocationInput, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return allocations.issue(conn, code, set_number, body, actor["username"])


@router.post("/matches/{code}/allocations/{allocation_id}/opening", status_code=201)
def open_can(code: str, allocation_id: int, body: OpeningInput, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return opening_witness.record(conn, code, allocation_id, body, actor["username"])


@router.post("/matches/{code}/allocations/{allocation_id}/incidents", status_code=201)
def report(code: str, allocation_id: int, body: IncidentInput, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return ball_changes.report(conn, code, allocation_id, body, actor["username"])


@router.post("/matches/{code}/allocations/{allocation_id}/replacement", status_code=201)
def replace(code: str, allocation_id: int, body: AllocationInput, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return ball_changes.replace(conn, code, allocation_id, body, actor["username"])
