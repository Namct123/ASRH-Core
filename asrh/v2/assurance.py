"""Controller-side deterministic analysis and synthetic authorization contracts."""
import math
from statistics import fmean
import time

from ..ledger import digest, encode
from .queue import inputs, simulate


def consume_fixture_ticket(q, ticket, expected, authenticated):
    """Test-only external verifier boundary. Never returns an evaluation capability."""
    keys = {"project_id","protocol_hash","candidate_hash","data_version","action","budget","expiry","approval_identity"}
    with q.transaction():
        if (not authenticated or set(ticket) != keys or encode(ticket) != encode(expected)
                or ticket["project_id"] != q.project or ticket["action"] != "fixture_only"
                or not ticket["approval_identity"] or not ticket["expiry"] > time.time()):
            raise ValueError("DENY")
        key = digest(encode(ticket))
        if q.sql("SELECT 1 FROM used WHERE ticket=?", (key,)).fetchone():
            raise ValueError("Replay denied")
        q.sql("INSERT INTO used VALUES(?)", (key,))
        q.record("fixture", "LIVE_ISOLATION_UNVERIFIED", parents=[q.last("project")["digest"]], binding=key)


def verify_claim(claim, evidence):
    """Controlled claims only. Free text needs human review."""
    if not evidence.get("sources") or evidence.get("level") not in ("SIMULATION", "SYNTHETIC"):
        raise ValueError("Unsupported evidence")
    if evidence["metric"] not in ("RMSE", "absolute_terminal") or not math.isfinite(evidence["delta"]):
        raise ValueError("Unknown endpoint")
    direction = "improved" if evidence["delta"] < 0 else "worse" if evidence["delta"] > 0 else "equal"
    expected = dict(evidence, direction=direction)
    if encode(expected) != encode(claim):
        raise ValueError("Unsupported claim")
    return expected


def analyze(q):
    with q.transaction():
        q.verify()
        p = q.frozen()
        if q.events("decision"):
            return q.last("decision")
        if q.stage == "DEVELOPMENT" and p["schema"] == 2:
            from .inference import analyze_units
            return analyze_units(q,p)
        if q.stage != "DEVELOPMENT" or p["worker"] != "oscillator":
            raise ValueError("Not an active virtual experiment")
        results = sorted(q.events("result"), key=lambda e:e["payload"]["job"])
        if [r["payload"]["job"] for r in results] != list(range(len(p["cases"]))):
            raise ValueError("Incomplete results")
        metrics = []
        for i, event in enumerate(results):
            req = inputs(p, i)
            rows = q.json(event["payload"]["artifacts"]["raw"])
            if rows != simulate(req):
                raise ValueError("Raw replay mismatch")
            alpha = req["c"]/2
            w = math.sqrt(4-alpha**2)
            def exact(t):
                return math.exp(-alpha*t)*(math.cos(w*t)+alpha/w*math.sin(w*t))
            errors = [abs(x-exact(step*req["dt"])) for step,x,_ in rows]
            metrics.append(dict(c=req["c"], terminal_m=abs(rows[-1][1]), max_error_m=max(errors),
                                mean_absolute_error_m=fmean(errors), source=event["digest"]))
        baseline = metrics[p["baseline"]]
        claims = []
        for i,m in enumerate(metrics):
            if i != p["baseline"]:
                delta = m["terminal_m"]-baseline["terminal_m"]
                fact = dict(metric="absolute_terminal", delta=delta, unit="m", level="SIMULATION",
                            population="synthetic", condition=m["c"], uncertainty=None,
                            sources=[baseline["source"], m["source"]])
                direction = "improved" if delta < 0 else "worse" if delta > 0 else "equal"
                claims.append(verify_claim(dict(fact, direction=direction), fact))
        outcome = "PASS" if all(c["delta"] < 0 for c in claims) else "NEGATIVE_RESULT"
        if any(m["max_error_m"] > p["tolerance"] for m in metrics):
            outcome = "INCONCLUSIVE"
        parents = [m["source"] for m in metrics]
        key = q.record("metrics", "virtual", {"metrics":q.object(metrics)}, parents)
        refs = [q.record("claim", c["direction"], {"claim":q.object(c)}, [key,*c["sources"]]) for c in claims]
        q.record("decision", outcome, parents=refs, threshold_m=0, tolerance_m=p["tolerance"],
                 limitation="Virtual deterministic scenarios only. No independent replicates.",
                 next_action="human review", rule=p["criterion"])
        q.transition("DEVELOPMENT_REVIEW", "human review required")
        return q.last("decision")
