"""Provide traceable unopened-can proof while excluding lab samples and broken seals."""
from core.errors import DomainError
from domain.contracts import Category
from domain.warehouse import can


def inspect(conn, code, proof, actor):
    item = can(conn, code, lock=True)
    if item["category"] != Category.STOCK:
        raise DomainError(409, "A sacrificial bounce sample cannot receive an unopened match certificate")
    if item["factory_seal"] != proof.observed_seal:
        raise DomainError(409, "Observed factory seal does not match the serialized can")
    return conn.execute(
        """
        INSERT INTO unopened_certificates(can_code,witness_ref,witnessed_at,intact,inspected_by)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
        """, (code, proof.witness_ref, proof.witnessed_at, proof.intact, actor),
    ).fetchone()


def require_certificate(conn, code, warmup):
    row = conn.execute("SELECT * FROM unopened_certificates WHERE can_code=%s", (code,)).fetchone()
    if row is None or not row["intact"] or row["witnessed_at"] > warmup:
        raise DomainError(409, "An intact unopened-can certificate before the match is required")
    return row
