"""Track physical ball lots, issued stock and sacrificial can samples."""
from core.errors import DomainError


def register_lot(conn, body):
    return conn.execute("INSERT INTO ball_lots(code,surface,source_ref) VALUES (%s,%s,%s) RETURNING *",
                        (body.code, body.surface, body.source_ref)).fetchone()


def register_can(conn, body):
    return conn.execute(
        "INSERT INTO ball_cans(code,lot,factory_seal,category) VALUES (%s,%s,%s,%s) RETURNING *",
        (body.code, body.lot, body.factory_seal, body.category),
    ).fetchone()


def can(conn, code, lock=False):
    query = "SELECT * FROM ball_cans WHERE code=%s"
    if lock:
        query += " FOR UPDATE"
    item = conn.execute(query, (code,)).fetchone()
    if item is None:
        raise DomainError(404, "Tennis can not found")
    return item


def lot(conn, code, *, lock=False):
    query = "SELECT * FROM ball_lots WHERE code=%s"
    if lock:
        query += " FOR UPDATE"
    item = conn.execute(query, (code,)).fetchone()
    if item is None:
        raise DomainError(404, "Tennis ball lot not found")
    return item


def stock(conn):
    return conn.execute(
        """
        SELECT b.*,c.intact,c.witness_ref,a.match_code,a.set_number
        FROM ball_cans b LEFT JOIN unopened_certificates c ON c.can_code=b.code
        LEFT JOIN can_allocations a ON a.can_code=b.code ORDER BY b.category,b.code LIMIT 150
        """
    ).fetchall()
