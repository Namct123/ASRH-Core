"""Trusted synthetic fixture; read JSON from stdin and emit one JSON response."""

import json
from statistics import mean
import sys
from time import process_time

start = process_time()
request = json.load(sys.stdin)
pairs = [baseline - candidate for baseline, candidate in
         zip(request["baseline"], request["candidate"], strict=True)]
print(json.dumps({"result": {"paired_improvements": pairs, "mean_paired_improvement": mean(pairs)},
                  "cpu_seconds": process_time() - start}))
