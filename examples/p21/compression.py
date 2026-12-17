"""Lossless compression of synthetic noise."""
import json
import random
import sys
import zlib

case = json.load(sys.stdin)
data = random.Random(case["seed"]).randbytes(case["input"]["size"])
packed = zlib.compress(data, case["input"]["level"])
if zlib.decompress(packed) != data:
    raise ValueError("Round trip failed")
print(json.dumps(dict(id=case["id"], metric="length", unit="byte",
                      baseline=len(data), candidate=len(packed),
                      raw=dict(roundtrip=True, version=zlib.ZLIB_RUNTIME_VERSION))))
