"""Dispatch durable bounce jobs for the queue worker."""
from core.errors import DomainError
from domain.qualification_jobs import assess
from domain.recheck_jobs import RECHECK_KIND, run_recheck


def run(conn, kind, payload, job_id=None):
    if kind == "qualify_match_lot":
        return assess(conn, payload["match"], payload["lot"])
    if kind == RECHECK_KIND:
        return run_recheck(conn, payload, job_id)
    raise DomainError(422, "Unknown tennis warehouse task")
