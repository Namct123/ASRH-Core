"""Additional acceptance probes. Run from repository root via python -m scripts.verify_v2_local."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import subprocess
import sys
import time

from asrh.ledger import digest
from asrh.v2.queue import Queue


def legacy(root):
    directory = root/"legacy"
    for command in (["freeze",str(directory),"examples/protocol.json","examples/worker.py","examples/input.json"],
                    ["run",str(directory)],["status",str(directory)]):
        subprocess.run([sys.executable,"-m","asrh",*command],check=True,capture_output=True)
    return directory


def hashes(directory):
    return {p.relative_to(directory).as_posix():digest(p.read_bytes()) for p in directory.rglob("*") if p.is_file()}


def probe(root):
    folder = legacy(root)
    before = hashes(folder)
    protocol = json.loads(Path("examples/v2/oscillator.json").read_bytes())
    protocol["timeout"] = 1
    with closing(Queue(root,"probe",True)) as q:
        q.register(protocol)
        q.move("PROTOCOL_LOCKED")
        q.move("DEVELOPMENT")
    crash = """import os,sys
from asrh.v2.queue import Queue
q=Queue(sys.argv[1],"probe")
a=q.claim("worker1")
os._exit(19 if a else 1)
"""
    assert subprocess.run([sys.executable,"-c",crash,str(root)]).returncode == 19
    time.sleep(1.2)
    with closing(Queue(root,"probe")) as q:
        assert q.drain() == 3
        assert len(q.events("failure")) == 1
        assert q.verify()
        e = q.last("result")
        with q.transaction():
            q.record("result",e["name"],e["payload"]["artifacts"],e["payload"]["parents"],job=e["payload"]["job"])
        try:
            q.verify()
        except ValueError as err:
            assert "Duplicate" in str(err)
        else:
            raise AssertionError("Duplicate event not detected")
    with closing(Queue(root,"timeout",True)) as q:
        q.register(protocol)
        q.move("PROTOCOL_LOCKED")
        q.move("DEVELOPMENT")
        run = subprocess.run
        def slow_worker(cmd, **kwargs):
            return run([sys.executable,"-I","-c","import time; time.sleep(10)"],**kwargs)
        with patch("asrh.v2.queue.subprocess.run",slow_worker):
            assert not q.run_one()
        assert q.last("failure")["payload"]["reason"] == "timeout"
    marker = "synthetic-test-secret-64538"
    with patch.dict(os.environ, {"ASRH_TEST_CREDENTIAL":marker}):
        proc = subprocess.run([sys.executable,"-m","asrh","v2","project","status","--workspace",
                               str(root),"--project","timeout"],capture_output=True,check=True)
        assert marker.encode() not in proc.stdout + proc.stderr
        assert not any(marker.encode() in f.read_bytes() for f in root.rglob("*") if f.is_file())
    assert before and hashes(folder) == before
    print(json.dumps(dict(passed=["A01","A06","B02","D02","F04","G05"],legacy_files=len(before),
                          scope="temporary fixture, slow subprocess, duplicate result event, environment marker")))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with TemporaryDirectory() as folder:
        probe(Path(folder))
