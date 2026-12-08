"""Expose ball lots, stock control and unopened factory seal inspections."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import seal_checks, warehouse
from domain.contracts import CanInput, CertificateInput, LotInput

router = APIRouter(tags=["赛球仓与封条"])


@router.get("/ball-stock")
def stock(_actor=Depends(allow())):
    with transaction() as conn:
        return {"stock": warehouse.stock(conn),
                "lots": conn.execute("SELECT * FROM ball_lots ORDER BY code LIMIT 50").fetchall()}


@router.post("/ball-lots", status_code=201)
def add_lot(body: LotInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return warehouse.register_lot(conn, body)


@router.post("/ball-cans", status_code=201)
def add_can(body: CanInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return warehouse.register_can(conn, body)


@router.post("/ball-cans/{code}/unopened-certificates", status_code=201)
def inspect(code: str, body: CertificateInput, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return seal_checks.inspect(conn, code, body, actor["username"])
