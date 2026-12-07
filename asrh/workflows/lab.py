"""Validated trusted worker execution, with a clean process on every attempt."""

from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from .ledger import IntegrityError, encode


class BudgetExhausted(ValueError):
    pass


class LabFailed(ValueError):
    pass


@dataclass(frozen=True)
class Laboratory:
    name: str
    source: Path
    dependencies: tuple[str, ...] = ()
    source_fragment: Path | None = None

    def source_bytes(self):
        source = self.source.read_bytes()
        if self.source_fragment is None:
            return source
        before, marker, main = source.partition(b'if __name__ == "__main__":')
        if not marker:
            raise IntegrityError("Worker entry point is missing")
        return before + self.source_fragment.read_bytes() + b"\n\n" + marker + main

    def environment(self):
        installed = {}
        for requirement in self.dependencies:
            package, expected = requirement.split("==")
            try:
                actual = version(package)
            except PackageNotFoundError as exc:
                raise ValueError(f"{self.name} requires {requirement}") from exc
            if actual != expected:
                raise ValueError(f"{self.name} requires {requirement}, found {actual}")
            installed[package] = actual
        return installed


_ROBOT = Path(__file__).with_name("robot.py")
TOOLS = {
    "analytical": Laboratory("analytical", _ROBOT),
    "mujoco": Laboratory("mujoco", _ROBOT,
                         ("mujoco==3.4.0", "numpy==2.3.5", "absl-py==2.5.1",
                          "etils==1.15.0", "glfw==2.11.0", "pyopengl==3.1.10",
                          "fsspec==2026.9.0", "typing-extensions==4.16.0", "zipp==4.1.2"),
                         Path(__file__).with_name("mujoco_plant.py")),
}
ENVIRONMENT_ALLOWLIST = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT")


def child_environment():
    return {key: os.environ[key] for key in ENVIRONMENT_ALLOWLIST if key in os.environ}


def validate_request(request):
    if not isinstance(request, dict):
        raise ValueError("Lab input must be an object")
    job = request.get("job")
    common = {"job", "seed", "count"}
    model_keys = {"parameters", "low_data_parameters"}
    allowed = {"checks": {"job"}, "train": common, "sensitivity": common,
               "validation": common | model_keys, "final": common | model_keys}
    if job not in allowed or set(request) != allowed[job]:
        raise ValueError("Unknown job or unexpected laboratory inputs")
    if job == "checks":
        return
    if type(request["seed"]) is not int or not 0 <= request["seed"] < 2**63:
        raise ValueError("Invalid random seed")
    if type(request["count"]) is not int or not 2 <= request["count"] <= 256:
        raise ValueError("Scenario count outside supported range")
    for key in model_keys.intersection(request):
        parameters = request[key]
        if not isinstance(parameters, dict) or set(parameters) != {"identified", "neural", "hybrid"}:
            raise ValueError("Invalid model parameters")
        for kind, rows in parameters.items():
            if len(rows) != (6 if kind == "identified" else 17) or any(
                len(row) != 2 or any(type(x) not in (int, float) or not math.isfinite(x)
                                    for x in row) for row in rows
            ):
                raise ValueError("Invalid model coefficient array")


def execute(ledger, name, request, source, budget, *, evaluator=False, laboratory=None):
    validate_request(request)
    if request["job"] == "final" and not evaluator:
        raise IntegrityError("Confirmatory jobs require the evaluator role")
    starts = ledger.events("job_start")
    reserved_seconds = sum(e["payload"]["time_reservation_s"] for e in starts)
    remaining = budget["max_lab_seconds"] - reserved_seconds
    if len(starts) >= budget["max_jobs"] or remaining <= 0:
        raise BudgetExhausted("Laboratory reservation ceiling reached")
    timeout = min(remaining, budget["job_timeout_seconds"])
    attempt = f"{name}-{len(starts) + 1}"
    input_key = ledger.object(request)
    source_bytes = ledger.get(source)
    versions = laboratory.environment() if laboratory else {}
    ledger.append("job_start", attempt, {
        "purpose": name, "time_reservation_s": timeout,
        "artifacts": {"input": input_key, "source": source},
        "environment": {"python": platform.python_version(), "os": platform.system(),
                        "architecture": platform.machine(), "third_party": versions},
    })
    data = {"purpose": name, "status": "failed", "artifacts": {}}
    start = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(dir=ledger.root, prefix="worker-") as tmp:
            script = Path(tmp) / "worker.py"
            script.write_bytes(source_bytes)
            flags = ["-I"] if versions else ["-I", "-S"]
            result = subprocess.run(
                [sys.executable, *flags, str(script)], cwd=tmp,
                input=encode(request), env=child_environment(),
                capture_output=True, timeout=timeout, check=False)
        data["exit_code"] = result.returncode
        if result.stderr:
            data["artifacts"]["stderr"] = ledger.put(result.stderr)
        if result.stdout:
            data["artifacts"]["stdout"] = ledger.put(result.stdout)
        if result.returncode:
            raise LabFailed(f"Laboratory process exited {result.returncode}")
        response = json.loads(result.stdout)
        if set(response) != {"result", "cpu_seconds"} or not (
            type(response["cpu_seconds"]) in (float, int)
            and math.isfinite(response["cpu_seconds"]) and response["cpu_seconds"] >= 0
        ):
            raise LabFailed("Invalid worker response")
        data["cpu_seconds"] = response["cpu_seconds"]
        data["stored_output_bytes"] = len(result.stdout) + len(result.stderr)
        data["artifacts"]["result"] = ledger.object(response["result"])
        data["status"] = "success"
        return data["artifacts"]["result"]
    except (subprocess.TimeoutExpired, OSError, ValueError, TypeError) as exc:
        data["error"] = type(exc).__name__
        if isinstance(exc, subprocess.TimeoutExpired):
            data["exit_code"] = None
            for channel in ("stdout", "stderr"):
                partial = getattr(exc, channel)
                if partial:
                    data["artifacts"][channel] = ledger.put(partial)
        raise LabFailed(f"{attempt}: {type(exc).__name__}") from exc
    finally:
        data["wall_seconds"] = time.monotonic() - start
        ledger.append("job_end", attempt, data)


def recover_interrupted_jobs(ledger):
    completed = {event["name"] for event in ledger.events("job_end")}
    for event in ledger.events("job_start"):
        if event["name"] not in completed:
            ledger.append("job_end", event["name"], {"purpose": event["payload"]["purpose"],
                          "status": "interrupted", "artifacts": {}})
