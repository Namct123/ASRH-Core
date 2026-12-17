"""Schema 2: a trusted Python transform per independent experimental unit."""
import json
import re

from ..ledger import encode


def strict_json(data):
    def fields(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return result

    obj = json.loads(data, object_pairs_hook=fields)
    encode(obj)  # also rejects NaN and Infinity
    return obj


def number(x):
    return type(x) in (int, float) and abs(x) <= 1e100


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi


def check_source(source):
    if not isinstance(source,bytes) or not source or len(source) > 1024*1024:
        raise ValueError("Supply a reviewed Python file up to 1 MiB with --worker")
    try:
        compile(source, "worker.py", "exec")
    except SyntaxError as exc:
        raise ValueError("Invalid worker syntax") from exc


def validate(p):
    keys = ("schema synthetic stage question hypothesis worker metrics baseline candidate "
            "criterion analysis timeout retries budget cases")
    require(set(p) == set(keys.split()) and type(p["schema"]) is int and p["schema"] == 2, "schema 2")
    require(type(p["synthetic"]) is bool and p["stage"] == "development", "development only")
    require(p["worker"] == "python" and p["criterion"] == "permutation", "worker or criterion")
    for k in ("question", "hypothesis", "baseline", "candidate"):
        require(isinstance(p[k], str) and p[k].strip(), k)
    require(p["baseline"] != p["candidate"], "identical arms")
    require(isinstance(p["metrics"], dict) and len(p["metrics"]) == 1, "one endpoint required")
    metric, unit = next(iter(p["metrics"].items()))
    require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,47}", metric)
            and isinstance(unit, str) and re.fullmatch(r"[a-zA-Z0-9%][a-zA-Z0-9%./ -]{0,31}", unit), "endpoint or unit")
    plan = p["analysis"]
    require(set(plan) == set("design replication alternative alpha confidence bootstrap seed missing permutations".split()),
            "analysis plan")
    require(plan["design"] in ("paired", "independent"), "design")
    require(isinstance(plan["replication"], str) and plan["replication"].strip(), "replication unit")
    require(plan["alternative"] in ("less", "greater", "two-sided"), "alternative")
    require(number(plan["alpha"]) and 0 < plan["alpha"] < 1 and number(plan["confidence"])
            and 0 < plan["confidence"] < 1, "alpha/confidence")
    require(integer(plan["seed"], 0, 2**63-1) and integer(plan["bootstrap"], 1000, 20000)
            and plan["missing"] == "reject", "resampling or missing policy")
    cases = p["cases"]
    require(isinstance(cases, list) and 2 <= len(cases) <= 256, "sample size")
    paired = plan["design"] == "paired"
    ids, seeds = set(), set()
    for case in cases:
        require(set(case) == ({"id","seed","input"} if paired else {"id","seed","input","arm"}), "case fields")
        require(isinstance(case["id"], str) and case["id"].strip() and case["id"] not in ids, "duplicate or empty id")
        require(integer(case["seed"], 0, 2**63-1) and case["seed"] not in seeds, "duplicate or invalid seed")
        require(isinstance(case["input"], dict), "case input")
        require(paired or case["arm"] in ("baseline", "candidate"), "arm")
        ids.add(case["id"])
        seeds.add(case["seed"])
    if not paired:
        count = sum(c["arm"] == "baseline" for c in cases)
        require(2 <= count <= len(cases)-2, "need two units per arm")
    draws = plan["permutations"]
    if draws == "exact":
        require(len(cases) <= (16 if paired else 18), "exact limit exceeded, specify Monte Carlo draws")
    else:
        require(integer(draws, 1000, 20000), "permutation count")
    b = p["budget"]
    require(integer(p["timeout"], 1, 60) and integer(p["retries"], 0, 10)
            and set(b) == {"cpu","tokens"} and integer(b["cpu"], len(cases)*p["timeout"], 10**7)
            and integer(b["tokens"], 0, 0), "budget")


def reports(p):
    try:
        validate(p)
    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        errors = [str(exc) if isinstance(exc, ValueError) else "invalid schema"]
    else:
        errors = []
    status = "PROTOCOL_UNSATISFIABLE" if errors else "PASS"
    matrix = "index,metric,unit,arm\n"
    graph = {}
    if not errors:
        metric, unit = next(iter(p["metrics"].items()))
        for i, case in enumerate(p["cases"]):
            matrix += f'{i},{metric},{unit},{case.get("arm","paired")}\n'
            graph[str(i)] = [metric]
    return {"preflight_report.json": dict(status=status, errors=errors),
            "preflight_report.md": "# "+status+"\n"+"\n".join(errors),
            "measurement_coverage_matrix.csv": matrix, "protocol_dependency_graph.json": graph}


def valid_output(p, index, data):
    case = p["cases"][index]
    arms = {case["arm"]} if "arm" in case else {"baseline", "candidate"}
    metric, unit = next(iter(p["metrics"].items()))
    return (isinstance(data, dict) and set(data) - {"raw"} == {"id", "metric", "unit"} | arms
            and data["id"] == case["id"] and data["metric"] == metric and data["unit"] == unit
            and all(number(data[k]) for k in arms))
