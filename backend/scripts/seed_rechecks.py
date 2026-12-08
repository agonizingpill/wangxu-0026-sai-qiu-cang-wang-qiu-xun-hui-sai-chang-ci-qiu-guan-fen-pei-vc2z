"""Install completed whole-can recheck records for the next-station candidate lots.

Runs the same per-can Gaussian-process code as the queue worker, so the
candidate lots already carry an auditable can-by-can recheck before the
90-minute pre-match window starts.  Idempotent: re-running adds nothing.
"""
import json

from psycopg.types.json import Jsonb

from core.bootstrap import migrate
from core.db import transaction
from domain.bounce_predictor import evidence_sha
from domain.can_recheck import recheck_lot

NEXT_TARGET = (60, 55)
CANDIDATE_LOTS = ("BL-NEXT-A", "BL-NEXT-B", "BL-NEXT-C")


def install(conn):
    installed = []
    for lot_code in CANDIDATE_LOTS:
        already = conn.execute(
            "SELECT 1 FROM lot_recheck_jobs WHERE lot=%s AND match_code IS NULL LIMIT 1",
            (lot_code,),
        ).fetchone()
        if already:
            continue
        readings = [dict(r) for r in conn.execute(
            """
            SELECT t.* FROM bounce_observations t JOIN ball_cans b ON b.code=t.sample_can
            WHERE b.lot=%s ORDER BY t.sample_can,t.open_minutes,t.humidity_pct
            """, (lot_code,),
        ).fetchall()]
        outcome = recheck_lot(readings, *NEXT_TARGET)
        job = conn.execute(
            "INSERT INTO jobs(kind,payload,status,result,completed_at) "
            "VALUES ('lot_recheck',%s,'succeeded',%s,now()) RETURNING id",
            (Jsonb({"lot": lot_code, "match": None,
                    "target_open_minutes": NEXT_TARGET[0],
                    "target_humidity_pct": NEXT_TARGET[1]}), Jsonb(outcome)),
        ).fetchone()
        recheck = conn.execute(
            """
            INSERT INTO lot_recheck_jobs
              (job_id,lot,match_code,target_open_minutes,target_humidity_pct,status,decision,
               passing_cans,total_cans,evidence_sha256,detail,completed_at)
            VALUES (%s,%s,NULL,%s,%s,'succeeded',%s,%s,%s,%s,%s,now()) RETURNING id
            """,
            (job["id"], lot_code, NEXT_TARGET[0], NEXT_TARGET[1], outcome["decision"],
             outcome["passing_cans"], outcome["sample_cans"],
             evidence_sha(readings), outcome["reason"]),
        ).fetchone()
        for can in outcome["cans"]:
            interval = can["modeled_interval_cm"]
            conn.execute(
                """
                INSERT INTO can_recheck_results
                  (recheck_id,sample_can,can_index,observations,mean_rebound_cm,std_cm,
                   lower_cm,upper_cm,status,detail)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (recheck["id"], can["sample_can"], can["can_index"], can["observations"],
                 can["mean_rebound_cm"], can["std_cm"],
                 interval[0] if interval else None, interval[1] if interval else None,
                 can["status"], can["detail"]),
            )
        installed.append(lot_code)
    return installed


def seed_rechecks():
    with transaction() as conn:
        return json.dumps(install(conn), ensure_ascii=False, sort_keys=True)


if __name__ == "__main__":
    migrate()
    print(seed_rechecks())
