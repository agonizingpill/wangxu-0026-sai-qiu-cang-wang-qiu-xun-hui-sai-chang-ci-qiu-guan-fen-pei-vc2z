"""Dispatch the durable Gaussian-process job for a match and lot."""
from core.errors import DomainError
from domain.qualification_jobs import assess


def run(conn, kind, payload):
    if kind != "qualify_match_lot":
        raise DomainError(422, "Unknown tennis warehouse task")
    return assess(conn, payload["match"], payload["lot"])
