"""Open a court-side incident and issue a separate certified replacement to the same set."""
from core.errors import DomainError
from domain.allocations import get_allocation, issue
from domain.match_calendar import get


def report(conn, code, allocation_id, incident, actor):
    get(conn, code, lock=True)
    allocation = get_allocation(conn, code, allocation_id)
    proof = conn.execute(
        "SELECT allocation_id FROM opening_witnesses WHERE allocation_id=%s", (allocation["id"],),
    ).fetchone()
    if proof is None:
        raise DomainError(409, "Only a can with a consumption witness can prompt a replacement")
    return conn.execute(
        """
        INSERT INTO replacement_incidents(allocation_id,incident_ref,reason,confirmed_by)
        VALUES (%s,%s,%s,%s) RETURNING *
        """, (allocation["id"], incident.incident_ref, incident.reason, actor),
    ).fetchone()


def replace(conn, code, allocation_id, proposed, actor):
    get(conn, code, lock=True)
    allocation = get_allocation(conn, code, allocation_id)
    if conn.execute("SELECT 1 FROM replacement_incidents WHERE allocation_id=%s", (allocation_id,)).fetchone() is None:
        raise DomainError(409, "The affected set requires a confirmed court-side incident")
    if conn.execute("SELECT 1 FROM can_allocations WHERE replaces=%s", (allocation_id,)).fetchone():
        raise DomainError(409, "That occurrence already has a replacement can")
    return issue(conn, code, allocation["set_number"], proposed, actor, previous=allocation_id)
