"""One prespecified mean contrast. All resampling is at the case level."""
from decimal import Decimal
from itertools import combinations, product
from math import floor
from random import Random
from statistics import fmean, stdev

from ..ledger import encode
from .experiment import strict_json, valid_output


def quantile(sorted_values, probability):
    x = (len(sorted_values)-1)*probability
    i = floor(x)
    return sorted_values[i] + (x-i)*(sorted_values[min(i+1,len(sorted_values)-1)]-sorted_values[i])


def scaled(values):
    # Decimal integer weights preserve ties in the permutation distribution.
    from fractions import Fraction
    numbers = [Fraction(str(x)) for x in values]
    places = max(0, max(-Decimal(str(x)).as_tuple().exponent for x in values))
    return [int(x*10**places) for x in numbers]


def permutation(a, b, plan):
    values = scaled(a+b)
    n, m = len(a), len(b)
    draws = plan["permutations"]
    exact = draws == "exact"
    rng = Random(plan["seed"])
    if plan["design"] == "paired":
        diffs = [y-x for x,y in zip(values[:n],values[n:])]
        observed = sum(diffs)
        if exact:
            samples = (sum(d*s for d,s in zip(diffs, signs)) for signs in product((-1,1), repeat=n))
        else:
            samples = (sum(d if rng.getrandbits(1) else -d for d in diffs) for _ in range(draws))
    else:
        total = sum(values)
        def score(indices):
            return sum(values[i] for i in indices)*(n+m)-total*m
        observed = score(range(n,n+m))
        pool = range(n+m)
        groups = combinations(pool,m) if exact else (rng.sample(pool,m) for _ in range(draws))
        samples = map(score,groups)
    alternative = plan["alternative"]
    count = hits = 0
    for value in samples:
        count += 1
        if alternative == "two-sided":
            hits += abs(value) >= abs(observed)
        elif alternative == "less":
            hits += value <= observed
        else:
            hits += value >= observed
    correction = int(not exact)
    return dict(method="exact" if exact else "monte_carlo", permutations=count,
                extreme=hits, p_value=(hits+correction)/(count+correction), sign=(observed>0)-(observed<0))


def statistics(p, rows):
    if len(rows) != len(p["cases"]) or not all(valid_output(p,i,row) for i,row in enumerate(rows)):
        raise ValueError("Missing or inconsistent measurement")
    plan = p["analysis"]
    a = [r["baseline"] for r in rows if "baseline" in r]
    b = [r["candidate"] for r in rows if "candidate" in r]
    test = permutation(a,b,plan)
    rng = Random(plan["seed"]+1)
    def sample(x):
        return fmean(rng.choices(x,k=len(x)))
    if plan["design"] == "paired":
        differences = [y-x for x,y in zip(a,b)]
        effects = sorted(sample(differences) for _ in range(plan["bootstrap"]))
        effect = fmean(differences)
    else:
        effects = sorted(sample(b)-sample(a) for _ in range(plan["bootstrap"]))
        effect = fmean(b)-fmean(a)
    tail = (1-plan["confidence"])/2
    reject = test["p_value"] <= plan["alpha"]
    adverse = ((plan["alternative"] == "less" and test["sign"] > 0)
               or (plan["alternative"] == "greater" and test["sign"] < 0))
    def summary(x):
        return dict(n=len(x), mean=fmean(x), sd=stdev(x))
    metric, unit = next(iter(p["metrics"].items()))
    return dict(metric=metric, unit=unit, plan=plan, baseline=summary(a), candidate=summary(b),
                effect=effect, ci=[quantile(effects,tail),quantile(effects,1-tail)],
                reject_null=reject, decision="PASS" if reject else "NEGATIVE_RESULT" if adverse else "INCONCLUSIVE",
                **test)


def analyze_units(q, p):
    events = sorted(q.events("result"), key=lambda e:e["payload"]["job"])
    if [e["payload"]["job"] for e in events] != list(range(len(p["cases"]))):
        raise ValueError("Incomplete results")
    rows = [q.json(e["payload"]["artifacts"]["raw"]) for e in events]
    stats = statistics(p,rows)
    metric = q.record("metrics","permutation",{"metrics":q.object(stats)},[e["digest"] for e in events])
    claim = q.record("claim","mean_difference",parents=[metric], metric=stats["metric"],
                     effect=stats["effect"], unit=stats["unit"], ci=stats["ci"],
                     level="SYNTHETIC" if p["synthetic"] else "EXPLORATORY")
    q.record("decision",stats["decision"],parents=[claim],p_value=stats["p_value"],
             reject_null=stats["reject_null"],alpha=p["analysis"]["alpha"],
             limitation="Development only. Independence and exchangeability require human review.",
             next_action="human review",rule=p["criterion"])
    q.transition("DEVELOPMENT_REVIEW","human review required")
    return q.last("decision")


def verify_statistics(q, p):
    """Recompute using recorded raw pairs without executing experiment code."""
    events = sorted(q.events("result"), key=lambda e: e["payload"]["job"])
    rows = [q.json(e["payload"]["artifacts"]["raw"]) for e in events]
    refs = q.last("project")["payload"]["artifacts"]
    outputs = {e["name"]:e for e in q.events("worker_output")}
    reservations = {e["name"]:e for e in q.events("reservation")}
    for i, event in enumerate(events):
        attempt = event["name"]
        output = outputs[attempt]["payload"]
        frozen = reservations[attempt]["payload"]["artifacts"]
        if (frozen["worker_source"] != refs["worker_source"] or frozen["protocol"] != refs["protocol"]
                or q.get(frozen["input"]) != encode(p["cases"][i]) or output["job"] != i
                or encode(strict_json(q.get(output["artifacts"]["stdout"]))) != encode(rows[i])):
            raise ValueError("Worker evidence mismatch")
    stats = statistics(p, rows)
    metric, claim, decision = (q.last(k) for k in ("metrics", "claim", "decision"))
    if (metric["payload"]["parents"] != [e["digest"] for e in events]
            or encode(stats) != q.get(metric["payload"]["artifacts"]["metrics"])
            or claim["payload"]["parents"] != [metric["digest"]]
            or any(claim["payload"][k] != stats[k] for k in ("effect","ci","metric","unit"))
            or decision["payload"]["parents"] != [claim["digest"]]
            or decision["name"] != stats["decision"]
            or decision["payload"]["alpha"] != p["analysis"]["alpha"]
            or decision["payload"]["p_value"] != stats["p_value"]
            or decision["payload"]["reject_null"] != stats["reject_null"]):
        raise ValueError("Statistical evidence mismatch")
