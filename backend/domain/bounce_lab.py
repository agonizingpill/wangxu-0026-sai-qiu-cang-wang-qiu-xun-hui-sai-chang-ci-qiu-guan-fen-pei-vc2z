"""Record standardized bounce trials from sacrificial cans only."""
from core.errors import DomainError
from domain.contracts import Category
from domain.warehouse import can, lot


def register(conn, sample):
    item = can(conn, sample.sample_can)
    if item["category"] != Category.LAB:
        raise DomainError(409, "Bounce lab trials require an opened sacrificial sample, not match stock")
    lot(conn, item["lot"], lock=True)
    return conn.execute(
        """
        INSERT INTO bounce_observations(sample_can,open_minutes,humidity_pct,rebound_cm,test_ref,drop_height_cm)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING *
        """, (sample.sample_can, sample.open_minutes, sample.humidity_pct, sample.rebound_cm, sample.test_ref, sample.drop_height_cm),
    ).fetchone()


def lot_observations(conn, lot_code):
    return conn.execute(
        """
        SELECT t.* FROM bounce_observations t JOIN ball_cans b ON b.code=t.sample_can
        WHERE b.lot=%s ORDER BY t.sample_can,t.open_minutes,t.humidity_pct LIMIT 500
        """, (lot_code,),
    ).fetchall()
