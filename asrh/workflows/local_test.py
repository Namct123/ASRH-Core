"""Offline experiments with frozen inputs and raw replay."""

from decimal import Decimal
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .ledger import IntegrityError, digest, encode, writer_lock
from .study import _is_record, record, trace


PREFIX = "local-test-"
LIMIT = 25_000_000
RUNTIME = f"{sys.implementation.name} {sys.version.split()[0]}"
METHODS = {
    "classification-error": {"columns": ["id", "truth", "baseline_prediction", "candidate_prediction",
                                         "baseline_score", "candidate_score"],
                             "metric": "Reduction in error rate at matched coverage"},
    "regression-mae": {"columns": ["id", "truth", "baseline_prediction", "candidate_prediction"],
                       "metric": "Reduction in mean absolute error"},
    "paired-mean": {"columns": ["id", "baseline_measurement", "candidate_measurement"],
                    "metric": "Difference in paired means in the frozen direction"},
    "simulation-convergence": {"columns": ["id", "reference", "coarse", "fine"],
                               "metric": "Virtual simulation error at two resolutions against a reference"},
    "observational-mean": {"columns": ["id", "group", "measurement_or_null"],
                           "metric": "Descriptive difference in means of two observed groups"},
}
SETUP_METHODS = {"simulation-convergence", "observational-mean"}


def settings(document):
    value = document.get("local_test")
    if not isinstance(value, dict):
        raise IntegrityError("Use a local experiment protocol template")
    method = value.get("method", "classification-error")
    if not isinstance(method, str) or method not in METHODS:
        raise IntegrityError("Unknown local experiment method; see experiment methods")
    classified = method == "classification-error"
    input_key = "setup_sha256" if method in SETUP_METHODS else "train_sha256"
    keys = {input_key, "evaluation_sha256", "cases", "primary", "timeout_seconds"}
    if method != "observational-mean":
        keys.add("min_improvement")
    keys |= {"coverage"} if classified else {"method", "unit"}
    if method == "paired-mean":
        keys.add("direction")
    elif method == "simulation-convergence":
        keys |= {"refinement_ratio", "min_order"}
    elif method == "observational-mean":
        keys.add("groups")
    if value.keys() - ({"method"} if classified else set()) != keys:
        raise IntegrityError(f"Use the local experiment protocol fields for {method}")
    if not classified and (not isinstance(value["unit"], str) or not 0 < len(value["unit"].strip()) <= 100):
        raise IntegrityError("Freeze the unit of the numeric outcome")
    if method == "paired-mean" and value["direction"] not in ("minimize", "maximize"):
        raise IntegrityError("Freeze whether larger or smaller measurements are better")
    if method == "simulation-convergence" and (
        type(value["refinement_ratio"]) is not int or not 2 <= value["refinement_ratio"] <= 64
        or type(value["min_order"]) is not int or not 1 <= value["min_order"] <= 8
    ):
        raise IntegrityError("Freeze an integer refinement ratio (2–64) and minimum order (1–8)")
    if method == "observational-mean":
        groups = value["groups"]
        if (not isinstance(groups, list) or len(groups) != 2
                or any(not isinstance(group, str) or not group.strip() for group in groups) or groups[0] == groups[1]):
            raise IntegrityError("Freeze two distinct observed groups in comparison order")
    train, evaluation = value[input_key], value["evaluation_sha256"]
    if not all(isinstance(key, str) and re.fullmatch("[0-9a-fA-F]{64}", key) for key in (train, evaluation)):
        raise IntegrityError("Freeze distinct preparation and evaluation SHA-256 digests")
    if train.lower() == evaluation.lower():
        raise IntegrityError("Freeze distinct preparation and evaluation SHA-256 digests")
    for name in (key for key in ("coverage", "min_improvement") if key in value):
        ratio = value[name]
        if not isinstance(ratio, list) or len(ratio) != 2 or not all(type(n) is int for n in ratio):
            raise IntegrityError(f"{name} needs a [numerator, denominator] ratio")
        top, bottom = ratio
        minimum = 1 if name == "coverage" else 0
        maximum = bottom if classified else 10**12
        if not 1 <= bottom <= 1_000_000 or not minimum <= top <= maximum:
            raise IntegrityError(f"{name} needs a valid nonnegative [numerator, denominator] ratio")
    numerator, denominator = value.get("coverage", (1, 1))
    cases, primary = value["cases"], value["primary"]
    if (not isinstance(cases, dict) or not isinstance(primary, str) or primary not in cases
            or not all(isinstance(name, str) and name.strip() and type(n) is int and 1 <= n * numerator // denominator
                       and n <= 1_000_000 for name, n in cases.items())):
        raise IntegrityError("Freeze expected case sizes, a primary case and at least one retained row per case")
    timeout = value["timeout_seconds"]
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise IntegrityError("Choose a worker timeout from 1 to 600 seconds")
    return {**value, "method": method, "train_sha256": train.lower(), "evaluation_sha256": evaluation.lower()}


def _read(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if not 0 < len(data) <= LIMIT:
        raise IntegrityError("A local experiment artifact must fit within 25 MB")
    return data


def _score_rows(raw, config):
    method = config["method"]
    classified = method == "classification-error"
    cases = json.loads(raw) if classified else json.loads(raw, parse_float=Decimal)
    if not isinstance(cases, dict) or cases.keys() != config["cases"].keys():
        raise IntegrityError("Evaluation must return all frozen cases")
    metrics = {}
    for name, rows in cases.items():
        count = config["cases"][name]
        if not isinstance(rows, list) or len(rows) != count:
            raise IntegrityError(f"Evaluation row count differs for {name}")
        ids = set()
        columns = len(METHODS[method]["columns"])
        for row in rows:
            if (not isinstance(row, list) or len(row) != columns or type(row[0]) not in (int, str)
                    or row[0] == "" or row[0] in ids):
                raise IntegrityError(f"Invalid or duplicate raw row in {name}")
            ids.add(row[0])
        if not classified:
            scorer = _observed_metrics if method == "observational-mean" else _numeric_metrics
            metrics[name] = scorer(rows, config)
            continue
        if any(not all(type(x) in (int, str) for x in row[1:4])
               or not all(type(x) is int or (type(x) is float and math.isfinite(x)) for x in row[4:])
               for row in rows):
            raise IntegrityError(f"Invalid classification label or confidence score in {name}")
        num, den = config["coverage"]
        kept = count * num // den
        errors = []
        for prediction, score in ((2, 4), (3, 5)):
            selected = sorted(rows, key=lambda row: row[score], reverse=True)[:kept]
            errors.append(sum(row[1] != row[prediction] for row in selected))
        baseline, candidate = errors
        delta = baseline - candidate
        floor, scale = config["min_improvement"]
        metrics[name] = {"rows": count, "retained": kept, "baseline_errors": baseline,
                         "candidate_errors": candidate, "delta_errors": delta,
                         "delta_percentage_points": 100 * delta / kept, "threshold_met": delta * scale >= floor * kept}
    return metrics


def _numeric_metrics(rows, config):
    method = config["method"]
    values = [tuple(_measurement(x) for x in row[1:]) for row in rows]
    if method in ("regression-mae", "simulation-convergence"):
        values = [(abs(truth - baseline), abs(truth - candidate)) for truth, baseline, candidate in values]
    baseline, candidate = (sum(column) / len(rows) for column in zip(*values))
    improvement = candidate - baseline if config.get("direction") == "maximize" else baseline - candidate
    metrics = {"rows": len(rows), "method": method, "unit": config["unit"], "baseline_mean": float(baseline),
            "candidate_mean": float(candidate), "improvement": float(improvement),
            "threshold_met": improvement >= Fraction(*config["min_improvement"])}
    if method == "simulation-convergence":
        ratio = config["refinement_ratio"]
        factor = baseline / candidate if candidate else None
        metrics.update(virtual=True, refinement_ratio=ratio, coarse_mae=float(baseline), fine_mae=float(candidate),
                       observed_order=math.log(float(factor), ratio) if factor else None,
                       threshold_met=bool(baseline and baseline >= candidate * ratio ** config["min_order"]
                                          and metrics["threshold_met"]))
        if baseline == candidate == 0:
            metrics["inconclusive"] = True
    return metrics


def _observed_metrics(rows, config):
    groups = {name: {"count": 0, "missing": 0, "total": Fraction()} for name in config["groups"]}
    excluded = 0
    for _, name, measurement in rows:
        if not isinstance(name, str) or not name.strip():
            raise IntegrityError("Observational rows require a nonempty group label")
        value = None if measurement is None else _measurement(measurement)
        if name not in groups:
            excluded += 1
        elif value is None:
            groups[name]["missing"] += 1
        else:
            groups[name]["count"] += 1
            groups[name]["total"] += value
    means = [cell["total"] / cell["count"] if cell["count"] else None for cell in groups.values()]
    difference = means[1] - means[0] if all(value is not None for value in means) else None
    for cell, mean in zip(groups.values(), means):
        del cell["total"]
        cell["mean"] = float(mean) if mean is not None else None
    return {"rows": len(rows), "method": config["method"], "unit": config["unit"], "groups": groups,
            "comparison": config["groups"], "excluded": excluded,
            "difference": float(difference) if difference is not None else None,
            "inconclusive": difference is None}


def _measurement(value):
    if type(value) not in (int, Decimal):
        raise IntegrityError("Numeric methods require finite JSON numbers")
    number = Decimal(value)
    if not number.is_finite() or number.copy_abs() > Decimal("1e100") or abs(number.as_tuple().exponent) > 100:
        raise IntegrityError("Numeric measurement falls outside the supported precision")
    return Fraction(number)


def _link(event, role):
    return {"event": event, "artifact": "attachment", "locator": role}


def _entry(ledger, prior, protocol, event, role):
    target = prior.get(event)
    if not _is_record(target, "evidence") or target["payload"]["protocol"] != protocol:
        raise IntegrityError("Local experiment links must use evidence from its frozen protocol")
    artifacts = target["payload"]["artifacts"]
    doc = ledger.json(artifacts["record"])
    if doc.get("local_test_role") != PREFIX + role or "attachment" not in artifacts:
        raise IntegrityError(f"Expected archived local experiment {role}")
    return doc, artifacts["attachment"]


def _pair(ledger, prior, protocol, config, roles):
    entries = {role: _entry(ledger, prior, protocol, event, role) for role, event in roles.items()}
    if entries["train"][1] != config["train_sha256"] or entries["evaluation"][1] != config["evaluation_sha256"]:
        raise IntegrityError("Archived inputs differ from the frozen split")
    fit, evaluated = entries["fit"][0], entries["raw"][0]
    if (fit["links"] != [_link(roles[r], r) for r in ("worker", "train")]
            or evaluated["links"] != [_link(roles[r], r) for r in ("worker", "evaluation", "fit")]
            or fit.get("runtime") != evaluated.get("runtime") or not isinstance(fit.get("runtime"), str)):
        raise IntegrityError("Execution evidence does not match the worker, inputs and frozen model")
    model_hash, raw_hash = entries["fit"][1], entries["raw"][1]
    if not isinstance(ledger.json(model_hash), dict):
        raise IntegrityError("Worker fit output must be a JSON object")
    metrics = _score_rows(ledger.get(raw_hash), config)
    primary = metrics[config["primary"]]
    if primary.get("inconclusive"):
        verdict = "inconclusive"
    elif config["method"] == "observational-mean":
        verdict = "descriptive"
    else:
        verdict = "supported" if primary["threshold_met"] else "falsified"
    return {"runtime": fit["runtime"], "model_sha256": model_hash, "raw_sha256": raw_hash,
            "metrics": metrics, "verdict": verdict}


ROLES = ("worker", "train", "evaluation", "fit", "raw")


def audit_receipt(ledger, document, artifact, prior):
    role = document["local_test_role"]
    if role not in (PREFIX + "result", PREFIX + "replay"):
        return
    protocol = document["protocol"]
    config = settings(ledger.json(prior[protocol]["payload"]["artifacts"]["record"]))
    receipt = ledger.json(artifact)
    roles = receipt.get("events") if isinstance(receipt, dict) else None
    if not isinstance(roles, dict) or roles.keys() != set(ROLES) or not all(isinstance(e, str) for e in roles.values()):
        raise IntegrityError("Malformed local experiment receipt")
    expected = {**_pair(ledger, prior, protocol, config, roles), "events": roles}
    links = [_link(roles[r], r) for r in ROLES]
    if role == PREFIX + "replay":
        original = receipt.get("original")
        if not isinstance(original, str):
            raise IntegrityError("Replay must identify its original result")
        _, attachment = _entry(ledger, prior, protocol, original, "result")
        baseline = ledger.json(attachment)
        if any(baseline["events"][r] != roles[r] for r in ("worker", "train", "evaluation")):
            raise IntegrityError("Replay must reuse the archived worker and both input artifacts")
        expected.update(original=original, byte_identical=all(
            expected[k] == baseline[k] for k in ("model_sha256", "raw_sha256")))
        links.append(_link(original, "original"))
    if document["links"] != links or encode(expected) != encode(receipt):
        raise IntegrityError("Local experiment receipt does not match archived execution")


def _record(ledger, protocol, role, data, links=(), **details):
    return record(ledger, {"kind": "evidence", "protocol": protocol, "actor": "ASRH local experiment",
                           "description": f"Local experiment {role}", "source": "Trusted local worker",
                           "locator": role, "links": list(links), "local_test_role": PREFIX + role, **details},
                  attachment=data)["digest"]


def _run_stage(ledger, protocol, config, stage, code, data, links, model=None):
    with TemporaryDirectory(prefix="asrh-local-test-") as folder:
        root = Path(folder)
        (root / "worker.py").write_bytes(code)
        (root / "data.csv").write_bytes(data)
        command = [sys.executable, "-I", "worker.py", stage, "data.csv"]
        if model is not None:
            (root / "model.json").write_bytes(model)
            command.append("model.json")
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        env.update(TEMP=folder, TMP=folder, TMPDIR=folder)
        failure = None
        with (root / "stdout").open("wb") as stdout, (root / "stderr").open("wb") as stderr:
            try:
                status = subprocess.run(command, cwd=root, env=env, stdout=stdout, stderr=stderr,
                                        timeout=config["timeout_seconds"], check=False).returncode
                if status:
                    failure = f"exit {status}"
            except (OSError, subprocess.TimeoutExpired) as exc:
                failure = type(exc).__name__
        output = b""
        if failure is None:
            try:
                output = _read(root / "stdout")
                item = json.loads(output)
                if not isinstance(item, dict):
                    raise IntegrityError("Expected JSON object")
                encode(item)
            except (ValueError, OSError) as exc:
                failure = str(exc)
        if failure is not None:
            logs = {}
            for name in ("stdout", "stderr"):
                with (root / name).open("rb") as stream:
                    logs[name] = stream.read(65_536).hex()
                logs[f"{name}_bytes"] = (root / name).stat().st_size
            event = _record(ledger, protocol, "failure", encode({"stage": stage, "failure": failure, **logs}), links)
            raise IntegrityError(f"Local {stage} failed; see Evidence Ledger event {event}")
        return output, _record(ledger, protocol, "fit" if stage in ("fit", "prepare") else "raw",
                               output, links, runtime=RUNTIME)


def _index(ledger):
    events = ledger.events()
    return ledger.audit(events=events), {row["digest"]: row for row in events}


def execute(ledger, *, paths=None, original=None, setup=False):
    lock = ledger.root / "local-test"
    lock.mkdir(exist_ok=True)
    with writer_lock(lock):
        state, prior = _index(ledger)
        current = state.get("study_records", {}).get("current_protocol")
        if original is None and current is None:
            raise IntegrityError("Freeze a local experiment protocol first")
        if original is not None and original not in prior:
            raise IntegrityError("No original local experiment result with that digest")
        protocol = current if original is None else prior[original]["payload"].get("protocol")
        if protocol is None:
            raise IntegrityError("Replay expects a local experiment result")
        config = settings(ledger.json(prior[protocol]["payload"]["artifacts"]["record"]))
        uses_setup = config["method"] in SETUP_METHODS
        if original is None:
            if setup != uses_setup:
                raise IntegrityError("This protocol requires --setup" if uses_setup else "This protocol requires --train")
            for event in prior.values():
                if (_is_record(event, "evidence") and event["payload"]["protocol"] == protocol
                        and ledger.json(event["payload"]["artifacts"]["record"]).get("local_test_role") == PREFIX + "result"):
                    raise IntegrityError("This protocol already has a result. Replay it, or freeze an amendment.")
            data = {role: _read(path) for role, path in paths.items()}
            if any(digest(data[r]) != config[f"{r}_sha256"] for r in ("train", "evaluation")):
                raise IntegrityError("Input file bytes differ from the frozen split")
            roles = {role: _record(ledger, protocol, role, blob) for role, blob in data.items()}
        else:
            _, attachment = _entry(ledger, prior, protocol, original, "result")
            baseline = ledger.json(attachment)
            if baseline["runtime"] != RUNTIME:
                raise IntegrityError(f"Replay requires the recorded runtime {baseline['runtime']}")
            roles = {r: baseline["events"][r] for r in ("worker", "train", "evaluation")}
            data = {r: ledger.get(_entry(ledger, prior, protocol, e, r)[1]) for r, e in roles.items()}
        prepare_stage, evaluate_stage = ("prepare", "evaluate") if uses_setup else ("fit", "evaluate-paired")
        model, roles["fit"] = _run_stage(ledger, protocol, config, prepare_stage, data["worker"], data["train"],
                                         [_link(roles[r], r) for r in ("worker", "train")])
        _, roles["raw"] = _run_stage(ledger, protocol, config, evaluate_stage, data["worker"], data["evaluation"],
                                     [_link(roles[r], r) for r in ("worker", "evaluation", "fit")], model)
        _, index = _index(ledger)
        try:
            receipt = {**_pair(ledger, index, protocol, config, roles), "events": roles}
        except ValueError as exc:
            failed = _record(ledger, protocol, "failure", encode({"stage": "score", "failure": str(exc)}),
                             [_link(roles["raw"], "raw")])
            raise IntegrityError(f"Local scoring failed; see Evidence Ledger event {failed}") from exc
        links = [_link(roles[r], r) for r in ROLES]
        if original is not None:
            receipt.update(original=original, byte_identical=all(
                receipt[k] == baseline[k] for k in ("model_sha256", "raw_sha256")))
            links.append(_link(original, "original"))
        event = _record(ledger, protocol, "result" if original is None else "replay", encode(receipt), links)
        return {"event": event, "protocol": protocol, **receipt}


def trace_result(ledger, event):
    chain = trace(ledger, event)
    root = chain["events"][-1]
    if root["record"].get("local_test_role") not in (PREFIX + "result", PREFIX + "replay"):
        raise IntegrityError("Trace expects a local experiment result or replay")
    return {**chain, "receipt": ledger.json(root["payload"]["artifacts"]["attachment"])}


def raw_result(ledger, event):
    chain = trace_result(ledger, event)
    return ledger.get(chain["receipt"]["raw_sha256"])
