"""Restart benchmark using cheap deterministic seed echoes, no external simulations."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from .queue import Queue, simulate


def protocol():
    return dict(schema=1, synthetic=True, question="Are committed seed echoes preserved?",
                hypothesis="No lost or duplicate results", worker="identity", metrics={"seed":"1"},
                baseline=0, criterion="identity", dependencies=[], timeout=5, retries=1,
                budget={"cpu":1280, "tokens":0}, splits={"train":[],"validation":[],"test":[]},
                cases=[dict(seed=i, stage="development", measurements={"seed":"1"}) for i in range(256)])


def process(q, count):
    for _ in range(count):
        a = q.claim("echo")
        if not a or not q.submit(a, simulate(a.request)):
            raise ValueError("Seed echo stopped")


def benchmark(root, project):
    start = time.perf_counter()
    child = subprocess.run([sys.executable, "-m", "asrh.v2.stress", str(root), project], timeout=120)
    if child.returncode != 17:
        raise ValueError("Expected interrupted process")
    restart = time.perf_counter()
    with closing(Queue(root, project)) as q:
        q.verify()
        before = q.events("result")
        if len(before) != 110:
            raise ValueError("commit boundary")
        process(q, 146)
        end = time.perf_counter()
        audit = q.verify()
        results = q.events("result")
        if (results[:110] != before or len(results) != 256 or q.spent() != 1280 or q.frozen() != protocol()
                or any(q.json(e["payload"]["artifacts"]["raw"]) != [i]
                       or e["payload"]["job"] != i or e["payload"]["seed"] != i for i,e in enumerate(results))):
            raise ValueError("Recovery invariant")
        data = dict(schema=1, synthetic=True, committed_before=110, resumed=146, total=len(results),
                    cpu_reserved=q.spent(), first_s=restart-start, resume_s=end-restart,
                    verification_s=time.perf_counter()-end, audit=audit)
        (q.root / "benchmark.json").write_text(json.dumps(data, indent=2))
        return data


if __name__ == "__main__":
    queue = Queue(Path(sys.argv[1]), sys.argv[2], True)
    queue.register(protocol())
    queue.move("PROTOCOL_LOCKED")
    queue.move("DEVELOPMENT")
    process(queue, 110)
    os._exit(17)
