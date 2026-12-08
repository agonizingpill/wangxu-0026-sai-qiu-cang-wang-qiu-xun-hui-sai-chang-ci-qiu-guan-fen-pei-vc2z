"""Capture seal consumption on the umpire's court-side witness slip."""
from core.errors import DomainError
from domain.allocations import get_allocation
from domain.match_calendar import get
from domain.warehouse import can


def record(conn, code, allocation_id, proof, actor):
    match = get(conn, code, lock=True)
    allocation = get_allocation(conn, code, allocation_id)
    item = can(conn, allocation["can_code"])
    if proof.observed_seal != item["factory_seal"]:
        raise DomainError(409, "Opening witness seal does not match the assigned can")
    if not match["warmup_at"] <= proof.opened_at < match["closes_at"]:
        raise DomainError(409, "Opening witness falls outside the match time window")
    if allocation["replaces"]:
        earlier = conn.execute(
            "SELECT opened_at FROM opening_witnesses WHERE allocation_id=%s", (allocation["replaces"],),
        ).fetchone()
        if proof.opened_at <= earlier["opened_at"]:
            raise DomainError(409, "Replacement opening must follow the prior can's opening")
    return conn.execute(
        """
        INSERT INTO opening_witnesses(allocation_id,umpire_ref,opened_at,observed_seal,recorded_by)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
        """, (allocation_id, proof.umpire_ref, proof.opened_at, proof.observed_seal, actor),
    ).fetchone()
