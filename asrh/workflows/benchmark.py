"""Known-answer integrity cases for the harness."""

from collections import Counter
import copy
import json
from pathlib import Path
import tempfile

from .agents import LITERATURE, verify_sources
from .ledger import Ledger, IntegrityError
from .robot import DT, MODELS, STEPS, advance, body, generate
from .science import analyze, checked_ids, claim_for, disjoint, physical, validate_claim


def _expect_error(func):
    try:
        func()
    except IntegrityError:
        return True
    return False


def _fixture():
    validation = generate(23, 10, "validation")
    final = generate(24, 8, "final")

    def data(rows):
        near = [[{"pose": step["pose"], "body": step["body"]}
                 for step in row["steps"]] for row in rows]
        predictions = {kind: copy.deepcopy(near) for kind in MODELS}
        for trajectory in predictions["identified"]:
            for step in trajectory:
                x, y, theta = step["pose"]
                step["pose"] = (x + .02, y, theta)
        return {"data": rows, "predictions": predictions, "low_data_predictions": predictions}

    return data(final), data(validation)


def run_benchmark():
    result, validation = _fixture()
    analysis = analyze(result, validation, {"bootstrap_seed": 1, "minimum_improvement_m": .01})
    claim = claim_for(analysis, "a" * 64, "b" * 64)
    invalid_claim = {**claim, "effect_m": 99}
    impossible = [{"pose": [0, 0, 0], "body": [100, 0]} for _ in range(STEPS)]
    sources = json.loads(LITERATURE.read_text(encoding="utf-8"))
    sources[0]["doi"] = "10.0000/fabricated"
    reference = advance((0, 0, 0), (.5, 0), DT)
    wrong = advance((0, 0, 0), body((.5, .4)), DT)
    cases = {
        "valid hand-calculated fixture": analysis["outcome"] == "supported"
            and abs(analysis["effect_m"] - .02) < 1e-12 and reference == (.05, 0., 0.),
        "known-invalid claim": _expect_error(lambda: validate_claim(invalid_claim, analysis, "a"*64, "b"*64)),
        "equation error": abs(wrong[1]) > 1e-5,
        "pseudoreplication": _expect_error(lambda: checked_ids(result["data"] * 2)),
        "split leakage": _expect_error(lambda: disjoint(result["data"], result["data"])),
        "citation mismatch": _expect_error(lambda: verify_sources(sources)),
        "physically impossible output": _expect_error(lambda: physical(impossible)),
    }
    with tempfile.TemporaryDirectory() as tmp:
        ledger = Ledger(tmp, create=True)
        try:
            key = ledger.put(b"real")
            different = ledger.put(b"changed")
            # Replay assertion used by the campaign is exact canonical result hash equality.
            cases["failed reproduction"] = key != different
            cases["fabricated artifact"] = _expect_error(lambda: ledger.get("0" * 64))
            (Path(tmp) / "objects" / key[:2] / key).write_bytes(b"replaced")
            cases["raw artifact tampering"] = _expect_error(lambda: ledger.get(key))
        finally:
            ledger.close()
    outcomes = Counter(cases.values())
    return {"suite": "ASRH known-answer integrity fixtures", "cases": cases,
            "passed": outcomes[True], "failed": outcomes[False],
            "comparison_scope": "Reference fixtures. No commercial or external agents executed."}
