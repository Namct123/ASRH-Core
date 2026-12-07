"""Trajectory-level evaluation and evidence-scoped claim verification."""

from dataclasses import asdict, dataclass
import math
import random
import statistics

from .ledger import IntegrityError
from .robot import MODELS, STEPS

METRICS = ("position_m", "heading_rad", "velocity_m_s")


@dataclass(frozen=True)
class Claim:
    claim_id: str
    statement: str
    status: str
    scope: str
    analysis_hash: str
    experiment_hash: str
    outcome: str
    effect_m: float


def distance(actual, expected, metric):
    if metric == "position_m":
        return math.dist(actual["pose"][:2], expected["pose"][:2])
    if metric == "heading_rad":
        return abs(math.remainder(actual["pose"][2] - expected["pose"][2], math.tau))
    return abs(actual["body"][0] - expected["body"][0])


def checked_ids(dataset):
    ids = [s["id"] for s in dataset]
    if not ids or len(set(ids)) != len(ids):
        raise IntegrityError("Duplicate or empty trajectory units")
    fingerprints = [tuple(tuple(step["command"]) for step in s["steps"]) for s in dataset]
    if len(set(fingerprints)) != len(ids):
        raise IntegrityError("Duplicate trajectory commands")
    return set(ids), set(fingerprints)


def disjoint(*datasets):
    ids, fingerprints = set(), set()
    for dataset in datasets:
        current, inputs = checked_ids(dataset)
        if ids & current or fingerprints & inputs:
            raise IntegrityError("Cross-split trajectory leakage")
        ids.update(current)
        fingerprints.update(inputs)


def physical(steps):
    if len(steps) != STEPS:
        raise IntegrityError("Unexpected rollout length")
    for step in steps:
        pose, body = step["pose"], step["body"]
        if len(pose) != 3 or len(body) != 2 or not all(math.isfinite(v) for v in (*pose, *body)):
            raise IntegrityError("Invalid physical state")
        if abs(body[0]) > 2 or abs(body[1]) > 8:
            raise IntegrityError("Rollout exceeds protocol physical bounds")


def trajectory_metrics(result, key="predictions"):
    data = result["data"]
    checked_ids(data)
    if set(result[key]) != set(MODELS):
        raise IntegrityError("Unexpected model set")
    summary = {}
    for model, predictions in result[key].items():
        if len(predictions) != len(data):
            raise IntegrityError("Missing or extra trajectory predictions")
        rows = []
        for truth, prediction in zip(data, predictions):
            physical(truth["steps"])
            physical(prediction)
            row = {"id": truth["id"], "shifted": truth["shifted"]}
            for metric in METRICS:
                errors = [distance(a, b, metric) for a, b in zip(prediction, truth["steps"])]
                row[metric] = math.sqrt(statistics.mean(error**2 for error in errors))
            row["endpoint_m"] = distance(prediction[-1], truth["steps"][-1], "position_m")
            rows.append(row)
        summary[model] = rows
    return summary


def analyze(result, validation, protocol):
    rows = trajectory_metrics(result)
    low = trajectory_metrics(result, "low_data_predictions")
    calibration = sorted(r["position_m"] for r in trajectory_metrics(validation)["hybrid"])
    rank = math.ceil((len(calibration) + 1) * .9)
    if rank > len(calibration):
        raise IntegrityError("Too few validation trajectories for the calibration quantile")
    radius = calibration[rank - 1]
    paired = [base["position_m"] - hybrid["position_m"]
              for base, hybrid in zip(rows["identified"], rows["hybrid"])]
    # The protocol fixes an equally weighted in-domain and shifted mixture.
    strata = [[p for p, row in zip(paired, rows["hybrid"]) if row["shifted"] == shifted]
              for shifted in (False, True)]
    if min(map(len, strata)) < 4 or len(strata[0]) != len(strata[1]):
        raise IntegrityError("Confirmatory mixture must have equally sized strata")
    rng = random.Random(protocol["bootstrap_seed"])
    bootstrap = sorted(
        math.fsum(statistics.mean(rng.choices(group, k=len(group))) for group in strata) / 2
        for _ in range(2000)
    )
    interval = [bootstrap[50], bootstrap[1949]]
    threshold = protocol["minimum_improvement_m"]
    if interval[0] > threshold:
        outcome = "supported"
    elif interval[1] <= threshold:
        outcome = "negative"
    else:
        outcome = "inconclusive"
    means = {kind: {metric: statistics.mean(row[metric] for row in model)
                    for metric in (*METRICS, "endpoint_m")} for kind, model in rows.items()}
    shifted = {kind: statistics.mean(row["position_m"] for row in model if row["shifted"])
               for kind, model in rows.items()}
    return {"trajectories": len(paired), "effect_m": statistics.mean(paired),
            "interval_m": interval, "threshold_m": threshold, "outcome": outcome,
            "model_means": means, "out_of_distribution_position_m": shifted,
            "low_data_position_m": {kind: statistics.mean(row["position_m"] for row in model)
                                    for kind, model in low.items()},
            "calibration_radius_m": radius,
            "coverage": {str(shifted).lower(): statistics.mean(
                row["position_m"] <= radius for row in rows["hybrid"] if row["shifted"] == shifted)
                for shifted in (False, True)},
            "trajectory_metrics": rows}


def claim_for(analysis, analysis_hash, experiment_hash):
    statuses = {"supported": "supported", "negative": "contradicted", "inconclusive": "inconclusive"}
    return asdict(Claim(
        "C-001", "Hybrid mean trajectory position RMSE improves over identified physics "
                 "by more than the frozen minimum effect.",
        statuses[analysis["outcome"]],
        ("Frozen MuJoCo simulator" if analysis.get("simulator") == "mujoco"
         else "Frozen analytical simulator") + ", equal nominal/shifted mixture",
        analysis_hash, experiment_hash, analysis["outcome"], analysis["effect_m"],
    ))


def validate_claim(claim, analysis, analysis_hash, experiment_hash):
    if claim != claim_for(analysis, analysis_hash, experiment_hash):
        raise IntegrityError("Claim does not match trusted analysis and executed experiment")
