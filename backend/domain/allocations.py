"""Tie a certified can to one set and consume the can exactly once."""
from core.errors import DomainError
from domain.contracts import Category
from domain.match_calendar import get
from domain import recheck_jobs
from domain.qualification_jobs import verify_job
from domain.seal_checks import require_certificate
from domain.warehouse import can


def issue(conn, code, set_number, body, actor, *, previous=None):
    match = get(conn, code, lock=True)
    if not 1 <= set_number <= match["sets"]:
        raise DomainError(409, "This set number is outside the match format")
    item = can(conn, body.can_code, lock=True)
    if item["category"] != Category.STOCK:
        raise DomainError(409, "Sacrificial lab cans cannot go to a tournament match")
    require_certificate(conn, item["code"], match["warmup_at"])
    recheck_rows = conn.execute(
        "SELECT 1 FROM match_lot_qualifications WHERE match_code=%s AND lot=%s LIMIT 1",
        (code, item["lot"]),
    ).fetchall()
    if recheck_rows:
        # New per-can flow: the latest recheck gates issuing; running rechecks block old rights.
        recheck_jobs.verify_qualification(conn, code, item["lot"])
    else:
        # Legacy GP flow retained for the original demo script.
        verify_job(conn, body.prediction_job, code, item["lot"])
    if conn.execute("SELECT 1 FROM can_allocations WHERE can_code=%s", (item["code"],)).fetchone():
        raise DomainError(409, "This physical can was already issued")
    return conn.execute(
        """
        INSERT INTO can_allocations(match_code,set_number,can_code,prediction_job,replaces,issued_by)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING *
        """, (code, set_number, item["code"], body.prediction_job, previous, actor),
    ).fetchone()


def get_allocation(conn, code, allocation_id):
    row = conn.execute(
        "SELECT * FROM can_allocations WHERE id=%s AND match_code=%s",
        (allocation_id, code),
    ).fetchone()
    if not row:
        raise DomainError(409, "Consumption or replacement must stay inside the same match")
    return row
