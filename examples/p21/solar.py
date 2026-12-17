"""Synthetic independent days. Virtual output only."""
import json
import random
import sys

case = json.load(sys.stdin)
irradiation = random.Random(case["seed"]).uniform(3, 6)
efficiency = {"baseline":0.18, "candidate":0.19}[case["arm"]]
energy = irradiation*case["input"]["area"]*efficiency
print(json.dumps({"id":case["id"], "metric":"energy", "unit":"kWh",
                  case["arm"]:energy, "raw":{"irradiation":irradiation, "efficiency":efficiency}}))
