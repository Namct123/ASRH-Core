"""Metadata-only preflight. Never resolve user-provided paths or import plugins."""
import csv
import io
import math
import sys

DOMAINS = ("ai", "energy", "computer-science", "robotics", "mechanical", "physics-ml", "digital-twin", "control", "statistics", "computational")
WORKERS = {"oscillator": {"terminal_m": "m", "max_error_m": "m"}, "identity": {"seed": "1"}}


def constitution(p, domain):
    if domain not in DOMAINS:
        raise ValueError("Unknown domain")
    return dict(schema=1, scope=domain, question=p["question"], methods=[p["worker"]],
                excluded=["physical", "sealed"], baseline=p["baseline"], metrics=p["metrics"],
                validation=p["criterion"], data="synthetic only" if p["synthetic"] else "local development", budget=p["budget"],
                automation=["development"], approval=["change scope", "evaluation", "publication"],
                stop=["budget", "integrity", "failure"], publication=False)


def policy(action, stage):
    if action in ("approve", "sealed", "physical"):
        return "DENY"
    if action in ("amend", "publish"):
        return "REQUIRE_APPROVAL"
    if stage in ("PAUSED", "FAILED", "HOLD", "ARCHIVED"):
        return "HOLD"
    return "ALLOW" if action in ("lock", "development", "review") else "DENY"


def preflight(p):
    if isinstance(p,dict) and p.get("schema") == 2:
        from .experiment import reports
        return reports(p)
    errors = []
    matrix = io.StringIO()
    writer = csv.writer(matrix)
    writer.writerow(["index", "stage", "metric", "unit", "covered"])
    graph = {}
    try:
        cases, worker, metrics = p["cases"], p["worker"], p["metrics"]
        if p["schema"] != 1 or p["synthetic"] is not True or not p["question"].strip() or not p["hypothesis"].strip():
            errors.append("scope")
        if set(p) - set("schema synthetic question hypothesis worker metrics cases baseline criterion tolerance dependencies steps duration timeout retries budget splits hardware".split()):
            errors.append("unknown fields")
        if (set(p["budget"]) != {"cpu","tokens"} or type(p["budget"]["tokens"]) != int
                or type(p["schema"]) != int or not isinstance(p["dependencies"],list)):
            errors.append("budget/schema")
        if not metrics or metrics != WORKERS.get(worker):
            errors.append("unsupported sources or units")
        if type(p["baseline"]) != int or not 0 <= p["baseline"] < len(cases) or len(cases) < 2:
            errors.append("baseline/sample")
        seeds = set()
        for i, case in enumerate(cases):
            if set(case) != ({"stage","seed","measurements","c"} if worker=="oscillator" else {"stage","seed","measurements"}):
                errors.append("unknown case fields")
            stage = case["stage"]
            if stage != "development":
                errors.append(f"ineligible stage {i}")
            if type(case["seed"]) != int or not 0 <= case["seed"] < 2**63 or case["seed"] in seeds:
                errors.append(f"seed {i}")
            seeds.add(case["seed"])
            graph[str(i)] = []
            for name, unit in metrics.items():
                ok = stage != "HOLD" and case["measurements"].get(name) == unit
                writer.writerow([i, stage, name, unit, int(ok)])
                if ok:
                    graph[str(i)].append(name)
                else:
                    errors.append(f"missing measurement {i}/{name}")
            if worker == "oscillator" and (type(case["c"]) not in (int,float) or not 0 <= case["c"] < 4):
                errors.append("underdamped only")
        if worker == "oscillator":
            if (p["criterion"] != "absolute_decrease" or type(p["steps"]) != int
                    or not 2 <= p["steps"] <= 10000 or not 0 < p["duration"] <= 100
                    or not 0 < p["tolerance"] < math.inf):
                errors.append("numerical design")
        elif p["criterion"] != "identity":
            errors.append("evaluator")
        ids = sum([p["splits"][k] for k in ("train", "validation", "test")], [])
        if ids or set(p["splits"]) != {"train","validation","test"}:
            errors.append("external populations prohibited")
        if (any(d not in sys.stdlib_module_names for d in p["dependencies"])
                or p.get("hardware", "cpu") != "cpu" or "path" in p):
            errors.append("dependency/hardware/path")
        if (any(type(n) != int or n < 0 for n in (p["timeout"], p["retries"], p["budget"]["cpu"]))
                or not 1 <= p["timeout"] <= 60 or p["budget"]["cpu"] < p["timeout"] * len(cases)
                or p["budget"]["tokens"] != 0):
            errors.append("budget")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        errors.append("invalid schema")
    status = "PASS" if not errors else "PROTOCOL_UNSATISFIABLE"
    return {"preflight_report.json": {"status": status, "errors": errors},
            "preflight_report.md": "# " + status + "\n" + "\n".join(errors),
            "measurement_coverage_matrix.csv": matrix.getvalue(),
            "protocol_dependency_graph.json": graph}
