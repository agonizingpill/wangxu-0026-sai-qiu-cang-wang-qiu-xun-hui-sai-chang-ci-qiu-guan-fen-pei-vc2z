"""Reserve court sessions and expose their surface and operating conditions."""
from core.errors import DomainError


def register(conn, body):
    court = conn.execute(
        "SELECT code FROM tournament_courts WHERE code=%s FOR UPDATE", (body.court,),
    ).fetchone()
    if not court:
        raise DomainError(404, "Tournament court not found")
    collision = conn.execute(
        "SELECT code FROM tournament_matches WHERE court=%s AND warmup_at<%s AND closes_at>%s LIMIT 1",
        (body.court, body.closes_at, body.warmup_at),
    ).fetchone()
    if collision:
        raise DomainError(409, "Another match already holds the court interval")
    return conn.execute(
        """
        INSERT INTO tournament_matches(code,court,warmup_at,closes_at,planned_open_minutes,humidity_pct,sets)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *
        """, (body.code, body.court, body.warmup_at, body.closes_at,
              body.planned_open_minutes, body.humidity_pct, body.sets),
    ).fetchone()


def get(conn, code, *, lock=False):
    query = """
    SELECT m.*,c.surface FROM tournament_matches m JOIN tournament_courts c ON c.code=m.court WHERE m.code=%s
    """
    if lock:
        query += " FOR UPDATE OF m"
    match = conn.execute(query, (code,)).fetchone()
    if not match:
        raise DomainError(404, "Tournament match not found")
    return match
