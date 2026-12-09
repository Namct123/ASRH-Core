"""Virtual Euler integration of a single thermal relaxation mode."""

from decimal import Decimal, localcontext
import json
from pathlib import Path
import sys


def evaluate(scenarios, setup):
    coarse = setup["coarse_steps"]
    fine = coarse * setup["refinement_ratio"]
    duration = Decimal(setup["duration_s"])
    rows = []
    with localcontext() as context:
        context.prec = 40
        for case in scenarios:
            initial = Decimal(case["theta0"])
            decay = Decimal(case["k"]) * duration
            exact = initial * (-decay).exp()
            coarse_value = initial * (1 - decay / coarse) ** coarse
            fine_value = initial * (1 - decay / fine) ** fine
            rows.append([case["id"], float(exact), float(coarse_value), float(fine_value)])
    return {"primary": rows}


if __name__ == "__main__":
    stage, data, *args = sys.argv[1:]
    settings = json.loads(Path(data).read_bytes(), parse_float=Decimal)
    if stage == "prepare" and not args:
        output = settings
    elif stage == "evaluate" and len(args) == 1:
        output = evaluate(settings, json.loads(Path(args[0]).read_bytes()))
    else:
        raise ValueError("Expected prepare SETUP or evaluate SCENARIOS STATE")
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
