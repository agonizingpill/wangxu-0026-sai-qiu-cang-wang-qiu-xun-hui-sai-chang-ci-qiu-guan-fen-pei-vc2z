"""In-memory stand-in for the psycopg connection used by the recheck modules.

It implements only the SQL shapes the recheck orchestration emits, so the
concurrency and lifecycle rules can be tested without a PostgreSQL server.
"""
from domain.bounce_predictor import evidence_sha


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self):
        self.jobs = []
        self.rechecks = []
        self.can_results = []
        self.qualifications = []
        self.observations = []
        self.lots = {}
        self.matches = {}
        self.cans = []
        self.allocations = []
        self._job_seq = 0
        self._recheck_seq = 0
        self._qual_seq = 0

    def add_lot(self, code, surface="hard"):
        self.lots[code] = {"code": code, "surface": surface, "source_ref": f"SRC-{code}"}

    def add_match(self, code, surface="hard", minutes=60, humidity=55):
        self.matches[code] = {"code": code, "surface": surface,
                              "planned_open_minutes": minutes, "humidity_pct": humidity}

    def add_observations(self, lot_code, can_levels, ages=(15, 60, 120), rhs=(35, 55, 75)):
        for index, baseline in enumerate(can_levels, start=1):
            can = f"LAB-{lot_code}-{index}"
            self.cans.append({"code": can, "lot": lot_code, "category": "lab_sample"})
            for age in ages:
                for rh in rhs:
                    self.observations.append({
                        "sample_can": can, "open_minutes": age, "humidity_pct": rh,
                        "rebound_cm": round(baseline - .035 * age - .018 * (rh - 50), 2),
                        "test_ref": f"{can}-{age}-{rh}", "drop_height_cm": 254,
                    })

    def add_stock_can(self, code, lot_code):
        self.cans.append({"code": code, "lot": lot_code, "category": "match_stock"})

    # -- minimal SQL interpreter -------------------------------------------------
    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        if s.startswith("SELECT kind,status,result FROM jobs"):
            return FakeResult([j for j in self.jobs if j["id"] == params[0]])
        if s.startswith("INSERT INTO jobs"):
            self._job_seq += 1
            payload = getattr(params[1], "obj", params[1])
            row = {"id": self._job_seq, "kind": params[0], "payload": payload,
                   "status": "queued", "result": None}
            self.jobs.append(row)
            return FakeResult([{"id": row["id"], "kind": row["kind"], "status": row["status"]}])
        if s.startswith("INSERT INTO lot_recheck_jobs"):
            self._recheck_seq += 1
            job_id, lot, match_code, minutes, humidity = params
            row = {"id": self._recheck_seq, "job_id": job_id, "lot": lot,
                   "match_code": match_code, "target_open_minutes": minutes,
                   "target_humidity_pct": humidity, "status": "running", "decision": None,
                   "passing_cans": None, "total_cans": None, "evidence_sha256": None,
                   "detail": None}
            self.rechecks.append(row)
            return FakeResult([row])
        if s.startswith("UPDATE lot_recheck_jobs SET status='failed'"):
            row = self._recheck_by_job(params[1])
            row.update(status="failed", detail=params[0])
            return FakeResult([])
        if s.startswith("UPDATE lot_recheck_jobs SET status='succeeded'"):
            (decision, passing, total, sha, detail, job_id) = params
            row = self._recheck_by_job(job_id)
            row.update(status="succeeded", decision=decision, passing_cans=passing,
                       total_cans=total, evidence_sha256=sha, detail=detail)
            return FakeResult([])
        if s.startswith("INSERT INTO can_recheck_results"):
            (job_id, sample_can, can_index, n, mean, std, lower, upper, status, detail) = params
            self.can_results.append({
                "recheck_id": self._recheck_by_job(job_id)["id"], "sample_can": sample_can,
                "can_index": can_index, "observations": n, "mean_rebound_cm": mean,
                "std_cm": std, "lower_cm": lower, "upper_cm": upper,
                "status": status, "detail": detail,
            })
            return FakeResult([])
        if s.startswith("UPDATE match_lot_qualifications SET decision='superseded'"):
            match_code, lot_code = params
            for q in self.qualifications:
                if q["match_code"] == match_code and q["lot"] == lot_code and q["decision"] == "qualified":
                    q["decision"] = "superseded"
            return FakeResult([])
        if s.startswith("INSERT INTO match_lot_qualifications"):
            (match_code, lot_code, _sub, job_id, decision, sha, minutes, humidity,
             passing, total) = params
            self._qual_seq += 1
            row = {"id": self._qual_seq, "match_code": match_code, "lot": lot_code,
                   "recheck_id": self._recheck_by_job(job_id)["id"], "job_id": job_id,
                   "decision": decision, "evidence_sha256": sha,
                   "target_open_minutes": minutes, "target_humidity_pct": humidity,
                   "passing_cans": passing, "total_cans": total}
            self.qualifications.append(row)
            return FakeResult([{"id": row["id"]}])
        if s.startswith("SELECT r.id FROM lot_recheck_jobs r"):
            match_code, lot_code = params
            rows = [{"id": r["id"]} for r in self.rechecks
                    if r["match_code"] == match_code and r["lot"] == lot_code and r["status"] == "running"]
            return FakeResult(rows)
        if s.startswith("SELECT q.*, r.target_open_minutes"):
            match_code = params[0]
            rows = []
            for q in self.qualifications:
                if q["match_code"] != match_code:
                    continue
                recheck = next(r for r in self.rechecks if r["id"] == q["recheck_id"])
                rows.append(dict(q, recheck_open_minutes=recheck["target_open_minutes"],
                                 recheck_humidity_pct=recheck["target_humidity_pct"],
                                 recheck_reason=recheck["detail"]))
            return FakeResult(rows)
        if s.startswith("SELECT q.*, r.evidence_sha256"):
            match_code, lot_code = params
            rows = [q for q in self.qualifications if q["match_code"] == match_code and q["lot"] == lot_code]
            joined = [dict(q, recheck_sha=q["evidence_sha256"]) for q in rows]
            return FakeResult(joined[-1:])
        if s.startswith("SELECT * FROM lot_recheck_jobs WHERE job_id="):
            return FakeResult([r for r in self.rechecks if r["job_id"] == params[0]])
        if s.startswith("SELECT * FROM can_recheck_results"):
            recheck_id = params[0]
            return FakeResult([c for c in self.can_results if c["recheck_id"] == recheck_id])
        if s.startswith("SELECT * FROM lot_recheck_jobs WHERE id="):
            return FakeResult([r for r in self.rechecks if r["id"] == params[0]])
        if s.startswith("SELECT * FROM lot_recheck_jobs WHERE lot="):
            return FakeResult([r for r in self.rechecks if r["lot"] == params[0]])
        if "FROM bounce_observations t JOIN ball_cans b" in s:
            lot_code = params[0]
            lot_cans = {c["code"] for c in self.cans if c["lot"] == lot_code}
            rows = [dict(r) for r in self.observations if r["sample_can"] in lot_cans]
            rows.sort(key=lambda r: (r["sample_can"], r["open_minutes"], r["humidity_pct"]))
            return FakeResult(rows)
        if s.startswith("SELECT 1 FROM match_lot_qualifications"):
            match_code, lot_code = params
            return FakeResult([{"1": 1} for q in self.qualifications
                               if q["match_code"] == match_code and q["lot"] == lot_code][:1])
        if s.startswith("SELECT") and "ball_lots l" in s:
            surface = params[0]
            out = []
            for lot_code, lot in self.lots.items():
                if lot["surface"] != surface:
                    continue
                lab = [c for c in self.cans if c["lot"] == lot_code and c["category"] == "lab_sample"]
                stock = any(c["lot"] == lot_code and c["category"] == "match_stock" for c in self.cans)
                latest = next((r for r in reversed(self.rechecks)
                               if r["lot"] == lot_code and r["status"] == "succeeded"), None)
                out.append({"code": lot_code, "surface": lot["surface"],
                            "source_ref": lot["source_ref"], "on_hand": stock,
                            "lab_can_count": len(lab),
                            "latest_recheck_id": latest["id"] if latest else None})
            return FakeResult(out)
        if s.startswith("SELECT m.*") or s.startswith("SELECT * FROM tournament_matches"):
            return FakeResult([self.matches[params[0]]] if params[0] in self.matches else [])
        if s.startswith("SELECT * FROM ball_lots WHERE code="):
            return FakeResult([self.lots[params[0]]] if params[0] in self.lots else [])
        if s.startswith("SELECT") and "can_allocations a JOIN ball_cans b" in s:
            match_code, lot_code = params
            rows = [{"id": i + 1, "set_number": 1, "can_code": a["can_code"], "replaces": None,
                     "issued_by": "admin", "prediction_job": a.get("prediction_job"), "lot": lot_code}
                    for i, a in enumerate(self.allocations)
                    if a["match_code"] == match_code and a.get("lot") == lot_code]
            return FakeResult(rows)
        raise AssertionError(f"unexpected SQL in fake connection: {s[:80]}")

    def _recheck_by_job(self, job_id):
        return next(r for r in self.rechecks if r["job_id"] == job_id)

    def evidence_sha(self, lot_code):
        lot_cans = {c["code"] for c in self.cans if c["lot"] == lot_code}
        rows = [dict(r) for r in self.observations if r["sample_can"] in lot_cans]
        return evidence_sha(rows)
