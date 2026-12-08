"""Durable per-can recheck jobs and match/lot qualification lifecycle.

A recheck recomputes every retained sample can independently.  While one is
running for a match/lot pair the previous qualification can no longer issue
cans; completed rechecks are append-only, and superseded rows stay in the
table so no calculation record is ever lost.  Cans already issued are never
touched.
"""
from core.errors import DomainError
from core.jobs import enqueue
from domain.bounce_lab import lot_observations
from domain.bounce_predictor import evidence_sha
from domain.can_recheck import MIN_RETAINED_CANS, recheck_lot
from domain.match_calendar import get as get_match
from domain.warehouse import lot as get_lot

RECHECK_KIND = "lot_recheck"


def _targets(conn, body):
    if body.match is None:
        if body.target_open_minutes is None or body.target_humidity_pct is None:
            raise DomainError(409, "A standalone recheck needs target opening minutes and humidity")
        get_lot(conn, body.lot)
        return None, body.target_open_minutes, body.target_humidity_pct
    match = get_match(conn, body.match)
    stock_lot = get_lot(conn, body.lot)
    if match["surface"] != stock_lot["surface"]:
        raise DomainError(409, "Ball lot is rated for a different court surface")
    return body.match, match["planned_open_minutes"], match["humidity_pct"]


def schedule(conn, body):
    match_code, minutes, humidity = _targets(conn, body)
    get_lot(conn, body.lot, lock=True)
    job = enqueue(conn, RECHECK_KIND, {
        "lot": body.lot, "match": match_code,
        "target_open_minutes": minutes, "target_humidity_pct": humidity,
    })
    row = conn.execute(
        """
        INSERT INTO lot_recheck_jobs
          (job_id, lot, match_code, target_open_minutes, target_humidity_pct, status)
        VALUES (%s,%s,%s,%s,%s,'running') RETURNING *
        """, (job["id"], body.lot, match_code, minutes, humidity),
    ).fetchone()
    if match_code is not None:
        # The old qualification stops issuing cans as soon as the recheck starts.
        conn.execute(
            """
            UPDATE match_lot_qualifications SET decision='superseded', superseded_at=now()
            WHERE match_code=%s AND lot=%s AND decision='qualified'
            """, (match_code, body.lot),
        )
    return {"job": job, "recheck": row}


def _readings(conn, lot_code):
    return conn.execute(
        """
        SELECT t.* FROM bounce_observations t JOIN ball_cans b ON b.code=t.sample_can
        WHERE b.lot=%s ORDER BY t.sample_can,t.open_minutes,t.humidity_pct LIMIT 5000
        """, (lot_code,),
    ).fetchall()


def _running_recheck(conn, job_id):
    row = conn.execute(
        "SELECT * FROM lot_recheck_jobs WHERE job_id=%s FOR UPDATE", (job_id,),
    ).fetchone()
    if row is None or row["status"] != "running":
        raise DomainError(409, "No running recheck matches this job")
    return row


def run_recheck(conn, payload, job_id):
    recheck = _running_recheck(conn, job_id)
    lot_code, match_code = payload["lot"], payload["match"]
    minutes, humidity = payload["target_open_minutes"], payload["target_humidity_pct"]
    assert recheck["lot"] == lot_code and recheck["job_id"] == job_id
    try:
        outcome = recheck_lot(_readings(conn, lot_code), minutes, humidity)
    except DomainError as exc:
        conn.execute(
            "UPDATE lot_recheck_jobs SET status='failed', detail=%s, completed_at=now() WHERE job_id=%s",
            (exc.detail, job_id),
        )
        raise
    except Exception as exc:  # a numeric failure must not leave a row stuck blocking issuing
        conn.execute(
            "UPDATE lot_recheck_jobs SET status='failed', detail=%s, completed_at=now() WHERE job_id=%s",
            (f"Recheck calculation failed: {exc}"[:400], job_id),
        )
        raise
    for can in outcome["cans"]:
        interval = can["modeled_interval_cm"]
        conn.execute(
            """
            INSERT INTO can_recheck_results
              (recheck_id, sample_can, can_index, observations, mean_rebound_cm, std_cm,
               lower_cm, upper_cm, status, detail)
            VALUES ((SELECT id FROM lot_recheck_jobs WHERE job_id=%s),%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (job_id, can["sample_can"], can["can_index"], can["observations"],
             can["mean_rebound_cm"], can["std_cm"],
             interval[0] if interval else None, interval[1] if interval else None,
             can["status"], can["detail"]),
        )
    conn.execute(
        """
        UPDATE lot_recheck_jobs SET status='succeeded', decision=%s, passing_cans=%s,
          total_cans=%s, evidence_sha256=%s, detail=%s, completed_at=now() WHERE job_id=%s
        """,
        (outcome["decision"], outcome["passing_cans"], outcome["sample_cans"],
         outcome["training_sha256"], outcome["reason"], job_id),
    )
    qualification_id = None
    if match_code is not None:
        conn.execute(
            """
            UPDATE match_lot_qualifications SET decision='superseded', superseded_at=now()
            WHERE match_code=%s AND lot=%s AND decision='qualified'
            """, (match_code, lot_code),
        )
        qualification_id = conn.execute(
            """
            INSERT INTO match_lot_qualifications
              (match_code, lot, recheck_id, job_id, decision, evidence_sha256,
               target_open_minutes, target_humidity_pct, passing_cans, total_cans)
            VALUES (%s,%s,(SELECT id FROM lot_recheck_jobs WHERE job_id=%s),%s,%s,%s,%s,%s,%s,%s)
            RETURNING id
            """,
            (match_code, lot_code, job_id, job_id, outcome["decision"],
             outcome["training_sha256"], minutes, humidity,
             outcome["passing_cans"], outcome["sample_cans"]),
        ).fetchone()["id"]
    return {**outcome, "lot": lot_code, "match": match_code,
            "job_id": job_id, "qualification_id": qualification_id}


def ensure_no_running_recheck(conn, match_code, lot_code):
    """Block issuing cans while a concurrent recheck may replace the evidence."""
    running = conn.execute(
        """
        SELECT r.id FROM lot_recheck_jobs r
        WHERE r.match_code=%s AND r.lot=%s AND r.status='running'
        ORDER BY r.id DESC LIMIT 1
        """, (match_code, lot_code),
    ).fetchone()
    if running:
        raise DomainError(409, "A can recheck is running for this match and lot; wait for it before issuing cans")


def verify_qualification(conn, match_code, lot_code):
    """Gate can issuing on the latest append-only recheck qualification."""
    ensure_no_running_recheck(conn, match_code, lot_code)
    row = conn.execute(
        """
        SELECT q.*, r.evidence_sha256 AS recheck_sha
        FROM match_lot_qualifications q
        JOIN lot_recheck_jobs r ON r.id=q.recheck_id
        WHERE q.match_code=%s AND q.lot=%s
        ORDER BY q.id DESC LIMIT 1
        """, (match_code, lot_code),
    ).fetchone()
    if row is None:
        raise DomainError(409, "Finish a per-can recheck qualification before issuing a match can")
    if row["decision"] != "qualified":
        raise DomainError(409, "The latest per-can recheck did not qualify this lot for the match")
    current_sha = evidence_sha(lot_observations(conn, lot_code))
    if row["evidence_sha256"] != current_sha:
        raise DomainError(409, "Bounce evidence changed since the recheck; rerun the can-by-can recheck")
    return row


def recheck_history(conn, lot_code):
    get_lot(conn, lot_code)
    jobs = conn.execute(
        "SELECT * FROM lot_recheck_jobs WHERE lot=%s ORDER BY id DESC LIMIT 50", (lot_code,),
    ).fetchall()
    return [dict(job, cans=conn.execute(
        "SELECT * FROM can_recheck_results WHERE recheck_id=%s ORDER BY can_index", (job["id"],),
    ).fetchall()) for job in jobs]


def candidates(conn, surface, transfer_minutes, deadline_minutes):
    rows = conn.execute(
        """
        SELECT l.*,
          EXISTS (SELECT 1 FROM ball_cans b WHERE b.lot=l.code AND b.category='match_stock') AS on_hand,
          (SELECT count(*) FROM ball_cans b WHERE b.lot=l.code AND b.category='lab_sample') AS lab_can_count,
          (SELECT r.id FROM lot_recheck_jobs r WHERE r.lot=l.code AND r.status='succeeded'
             ORDER BY r.completed_at DESC LIMIT 1) AS latest_recheck_id
        FROM ball_lots l WHERE l.surface=%s ORDER BY l.code
        """, (surface,),
    ).fetchall()
    result = []
    for row in rows:
        latest = None
        if row["latest_recheck_id"]:
            latest = conn.execute(
                "SELECT * FROM lot_recheck_jobs WHERE id=%s", (row["latest_recheck_id"],),
            ).fetchone()
        fully_rechecked = bool(
            latest and latest["total_cans"] is not None
            and latest["total_cans"] >= MIN_RETAINED_CANS
            and latest["total_cans"] == row["lab_can_count"]
        )
        feasible = row["on_hand"] or transfer_minutes <= deadline_minutes
        result.append({
            "lot": row["code"], "surface": row["surface"], "source_ref": row["source_ref"],
            "on_hand": row["on_hand"], "transfer_minutes": None if row["on_hand"] else transfer_minutes,
            "feasible_before_deadline": feasible,
            "fully_rechecked": fully_rechecked,
            "latest_recheck": latest,
            "rank_score": (
                (1 if latest and latest["decision"] == "qualified" else 0),
                1 if row["on_hand"] else 0,
                1 if fully_rechecked else 0,
            ),
        })
    result.sort(key=lambda item: item["rank_score"], reverse=True)
    for item in result:
        item.pop("rank_score")
    return result


def qualification_readout(conn, match_code):
    get_match(conn, match_code)
    rows = conn.execute(
        """
        SELECT q.*, r.target_open_minutes AS recheck_open_minutes,
               r.target_humidity_pct AS recheck_humidity_pct, r.detail AS recheck_reason
        FROM match_lot_qualifications q
        JOIN lot_recheck_jobs r ON r.id=q.recheck_id
        WHERE q.match_code=%s ORDER BY q.id DESC
        """, (match_code,),
    ).fetchall()
    readout = []
    for row in rows:
        cans = conn.execute(
            "SELECT * FROM can_recheck_results WHERE recheck_id=%s ORDER BY can_index",
            (row["recheck_id"],),
        ).fetchall()
        issued = conn.execute(
            """
            SELECT a.id, a.set_number, a.can_code, a.replaces, a.issued_by, a.prediction_job,
                   b.lot
            FROM can_allocations a JOIN ball_cans b ON b.code=a.can_code
            WHERE a.match_code=%s AND b.lot=%s ORDER BY a.set_number, a.id
            """, (match_code, row["lot"]),
        ).fetchall()
        readout.append({**dict(row), "can_evidence": cans, "issued_cans": issued})
    return readout
