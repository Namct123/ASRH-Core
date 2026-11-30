"""Freeze and execute a development protocol against an evidence ledger."""

from contextlib import contextmanager
import json
import math
from pathlib import Path

from .lab import Laboratory, execute, recover_interrupted_jobs
from .ledger import IntegrityError, Ledger


@contextmanager
def open_ledger(root, *, create=False):
    ledger = Ledger(root, create=create)
    try:
        yield ledger
    finally:
        ledger.close()


def freeze(root, protocol_path, worker_path, input_path):
    protocol = json.loads(Path(protocol_path).read_bytes())
    request = json.loads(Path(input_path).read_bytes())
    worker = Path(worker_path).read_bytes()
    if not isinstance(protocol, dict) or set(protocol) != {
        "id", "question", "hypothesis", "primary_metric", "stage", "budget", "dependencies"
    }:
        raise ValueError("Unexpected protocol fields")
    if protocol["stage"] not in ("development", "exploratory"):
        raise ValueError("This runner accepts only development and exploratory protocols")
    for field in ("id", "question", "hypothesis", "primary_metric"):
        if not isinstance(protocol[field], str) or not protocol[field].strip():
            raise ValueError(f"Missing protocol text: {field}")
    budget = protocol["budget"]
    if not isinstance(budget, dict) or set(budget) != {
        "max_jobs", "max_lab_seconds", "job_timeout_seconds"
    }:
        raise ValueError("Unexpected budget fields")
    if type(budget["max_jobs"]) is not int or budget["max_jobs"] < 1:
        raise ValueError("Invalid job limit")
    for key in ("max_lab_seconds", "job_timeout_seconds"):
        limit = budget[key]
        if type(limit) not in (int, float) or not math.isfinite(limit) or limit <= 0:
            raise ValueError(f"Invalid time limit: {key}")
    dependencies = protocol["dependencies"]
    if not isinstance(dependencies, list) or any(
        not isinstance(dep, str) or len(dep.split("==")) != 2
        or not all(part.strip() for part in dep.split("==")) for dep in dependencies
    ):
        raise ValueError("Dependencies must be a list of package==version strings")
    if not isinstance(request, dict):
        raise ValueError("Worker input must be a JSON object")
    compile(worker, "<worker>", "exec")
    with open_ledger(root, create=True) as ledger, ledger.writer():
        if ledger.events():
            raise IntegrityError("Campaign already exists; freeze a revision in a new directory")
        artifacts = {"protocol": ledger.object(protocol), "source": ledger.put(worker),
                     "input": ledger.object(request)}
        ledger.append("protocol_frozen", protocol["id"], {"artifacts": artifacts})
        return artifacts


def run(root):
    with open_ledger(root) as ledger, ledger.writer():
        ledger.audit()
        frozen = ledger.latest("protocol_frozen")
        if frozen is None:
            raise IntegrityError("Campaign has no frozen protocol")
        recover_interrupted_jobs(ledger)
        artifacts = frozen["artifacts"]
        protocol = ledger.json(artifacts["protocol"])
        worker = Laboratory(protocol["id"], Path("worker.py"), tuple(protocol["dependencies"]))
        result = execute(ledger, protocol["id"], ledger.json(artifacts["input"]),
                         artifacts["source"], protocol["budget"], laboratory=worker)
        return {"result_sha256": result, "result": ledger.json(result)}


def status(root):
    with open_ledger(root) as ledger:
        ledger.db.execute("BEGIN")
        audit = ledger.audit()
        frozen = ledger.latest("protocol_frozen")
        if frozen is None:
            raise IntegrityError("Campaign has no frozen protocol")
        starts = ledger.events("job_start")
        return {
            "protocol": ledger.json(frozen["artifacts"]["protocol"]),
            "frozen_artifacts": frozen["artifacts"],
            "reserved_wall_seconds": sum(row["payload"]["time_reservation_s"] for row in starts),
            "attempts": ledger.events("job_end"), "starts": starts, "audit": audit,
        }
