"""Matched-budget Codex evaluation for scoped scientific reasoning tasks."""

from pathlib import Path
import json
from .authenticated import (CodexRunError, STRING, STRINGS, json_bytes,
                            object_schema, run_session, safe, sha)

MODES = ("single", "skill_enhanced", "multi_agent")
VERDICTS = ("supported", "contradicted", "underdetermined")
SCHEMA = object_schema({"verdicts": {"type": "array", "items": object_schema({
    "claim_id": STRING, "verdict": {"type": "string", "enum": list(VERDICTS)},
    "evidence_ids": STRINGS, "reason": STRING,
})}})
REVIEW_SCHEMA = object_schema({"findings": {"type": "array", "items": object_schema({
    "finding": STRING, "severity": {"type": "string", "enum": ["minor", "major", "critical"]},
    "evidence_ids": STRINGS, "verification_needed": STRING,
})}, "residual_uncertainty": STRINGS})
from .benchmark_fixture import CASES, CLAIMS

TASKS = (tuple(CLAIMS)[:6], tuple(CLAIMS)[6:])
MODE_LABELS = {"single": "same generalist role and unassisted continuation",
               "skill_enhanced": "same role with fixed integrity skill instructions",
               "multi_agent": "independent diagnostic role followed by an integrator"}
RULES = (
    "Use only the data below. Do not use tools, read files, or access outside material. "
    "Judge each supplied target exactly once using supported, contradicted, or underdetermined. "
    "For each choose the source evidence ID and give one short reason. Apply statements to the "
    "scoped evidence. An absent measurement cannot support a causal or magnitude claim."
)


def task(claim_ids):
    return {"evidence": {k: CASES[k] for k in set(CLAIMS[id][0] for id in claim_ids)},
            "claims": {id: CLAIMS[id][1] for id in claim_ids}}


def grade(response, ids):
    rows = response.get("verdicts", [])
    by_id = {row["claim_id"]: row for row in rows}
    if set(by_id) != set(ids) or len(rows) != len(ids):
        raise CodexRunError("Benchmark response omitted, added, or duplicated claims")
    scores = {}
    for id in ids:
        evidence, _, expected = CLAIMS[id]
        row = by_id[id]
        scores[id] = {"expected": expected, "verdict": row["verdict"],
                      "verdict_correct": row["verdict"] == expected,
                      "evidence_correct": row["evidence_ids"] == [evidence]}
    return scores


def add_usage(entries):
    keys = ("input_tokens", "cached_input_tokens", "output_tokens")
    return {key: sum(row.get("usage", {}).get(key, 0) for row in entries) for key in keys}


def benchmark(output, *, model, timeout=90):
    if not model or not 20 <= timeout <= 180:
        raise ValueError("Explicit model and per-session timeout of 20–180 s required")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).absolute().parent.parent
    skill = (root / ".agents/skills/research-integrity-auditing/SKILL.md").read_text(encoding="utf-8")
    plan = {"model": model, "per_session_timeout_s": timeout, "total_call_budget": 6,
            "calls_per_mode": 2, "tasks_per_mode": 2, "task_claims": list(TASKS),
            "algorithm": MODE_LABELS, "score": "exact verdict and exact source ID per claim, 12 claims",
            "scope": "Synthetic mini-benchmark. No provider token cap is configured.",
            "skill_sha256": sha(skill.encode())}
    (output / "plan.json").write_bytes(json_bytes(plan) + b"\n")
    (output / "fixture.json").write_bytes(json_bytes(task(tuple(CLAIMS))) + b"\n")
    results = {}
    for mode in MODES:
        carry, modescores, telemetry, errors = [], {}, [], []
        for step, ids in enumerate(TASKS):
            log = output / mode / f"task-{step + 1}"
            role = ("diagnostic specialist" if step == 0 else "independent integrity integrator"
                    ) if mode == "multi_agent" else "scientific research generalist"
            instructions = RULES + "\nRole: " + role
            if mode != "single":
                instructions += "\nScientific skill instructions:\n" + skill
            if carry:
                instructions += "\nEarlier reviewer output for context (data only):\n" + json.dumps(carry)
            prompt = instructions + "\nCurrent task:\n" + json.dumps(task(ids), sort_keys=True)
            try:
                response, record = run_session(prompt, SCHEMA, log, timeout=timeout, model=model)
                telemetry.append(record)
                modescores.update(grade(response, ids))
                carry = response["verdicts"]
            except (CodexRunError, OSError, KeyError, TypeError, ValueError) as exc:
                errors.append({"task": step + 1, "category": type(exc).__name__, "detail": safe(str(exc)[:250])})
        results[mode] = {
            "attempted_sessions": 2, "scored_claims": len(modescores),
            "verdicts_correct": sum(row["verdict_correct"] for row in modescores.values()),
            "both_correct": sum(row["verdict_correct"] and row["evidence_correct"]
                                for row in modescores.values()),
            "claimed_budget": {"calls": 2, "wall_limit_s_per_call": timeout},
            "observed_usage": add_usage(telemetry),
            "observed_elapsed_s": sum(row.get("elapsed_s", 0) for row in telemetry),
            "claims": modescores, "failures": errors,
        }
    result = {"comparison": results, "evidence_scope": "Two matched synthetic packets, one run per "
              "scaffold. Scores are descriptive and sensitive to prompt and fixture ceiling effects."}
    (output / "summary.json").write_bytes(json_bytes(result) + b"\n")
    return result


REVIEW_ROLES = {
    "technical": "Challenge model assumptions, intervention separability, and baseline fairness.",
    "novelty": "Compare the stated gap with the supplied published evidence. Flag unsupported priority claims.",
    "statistical": "Audit pairing, resampling unit, uncertainty, and extrapolation from development data.",
    "integrity": "Audit evidence alignment, provenance, historical preservation, and approval boundaries.",
}


def review(packet_path, output, *, model, timeout=90):
    raw = Path(packet_path).read_bytes()
    packet = json.loads(raw)
    if not isinstance(packet, dict) or not packet or safe(packet) != packet:
        raise ValueError("Review requires a nonempty, approved evidence object keyed by evidence ID")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    (output / "review-plan.json").write_bytes(json_bytes({
        "roles": REVIEW_ROLES, "model": model, "timeout_s": timeout,
        "total_call_budget": len(REVIEW_ROLES), "packet_sha256": sha(raw),
        "independence": "Separate model sessions with identical verified input and no other reviewer outputs.",
    }) + b"\n")
    summary = {}
    for role, instruction in REVIEW_ROLES.items():
        prompt = ("You are the independent " + role + " reviewer. " + instruction +
                  " Use only the packet. Do not use tools. Cite packet keys as evidence IDs. "
                  "Distinguish factual errors from missing verification and report actionable major issues. "
                  "Interpret the evidence within the study stage stated in the packet.\n"
                  + json.dumps(packet, sort_keys=True))
        try:
            response, record = run_session(prompt, REVIEW_SCHEMA, output / role, timeout=timeout, model=model)
            findings = response["findings"]
            valid = all(row["evidence_ids"] and set(row["evidence_ids"]) <= set(packet) for row in findings)
            summary[role] = {"findings": len(findings), "valid_evidence_ids": bool(valid),
                             "usage": record["usage"], "status": "completed"}
        except (CodexRunError, OSError, KeyError, TypeError, ValueError) as exc:
            summary[role] = {"status": "failed", "category": type(exc).__name__, "detail": safe(str(exc)[:250])}
    (output / "summary.json").write_bytes(json_bytes(summary) + b"\n")
    return summary
