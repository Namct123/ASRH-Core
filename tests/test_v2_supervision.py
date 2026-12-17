"""Real child processes and temporary synthetic projects only."""
import subprocess
import sys
import time
from unittest.mock import patch

import test_v2
from asrh.ledger import digest, encode
from asrh.v2.queue import Queue, inputs, simulate
from asrh.v2.view import snapshot


# Execute the actual worker entry point, holding its execution guard during the delay.
SLOW = """
import runpy, sys, time
from pathlib import Path
directory = Path(sys.argv.pop(1))
sys.argv.pop(0)
ns = runpy.run_path(sys.argv[0])
original = ns["simulate"]
def delayed(req):
    memory = bytearray(8*1024*1024)
    (directory/"ready").touch()
    end = time.monotonic()+15
    while not (directory/"release").exists() and time.monotonic()<end:
        time.sleep(.02)
    return original(req)
ns["main"].__globals__["simulate"] = delayed
ns["main"]()
"""

CONTROLLER = """
import sys
from asrh.v2.queue import Queue
q=Queue(sys.argv[1],"demo")
cmd=q.command
def slow(a):
    python,flag,*args=cmd(a)
    return [python,flag,"-c",sys.argv[2],sys.argv[1],*args]
q.command=slow
sys.exit(0 if q.run_one("slow") else 1)
"""


class Supervision(test_v2.Fixture):
    def start(self):
        self.p.update(timeout=10, budget={"cpu":50, "tokens":0})
        q = self.project(cls=Queue)
        q.register(self.p)
        q.move("PROTOCOL_LOCKED")
        q.move("DEVELOPMENT")
        self.assertEqual(q.drain(2), 2)
        return q

    def check_results(self, q, attempts):
        q.verify()
        self.assertEqual(len(q.events("result")), 3)
        self.assertEqual(q.spent(), attempts*10)
        for i, job in enumerate(q.jobs()):
            expected = simulate(inputs(self.p,i))
            self.assertEqual(job["seed"],self.p["cases"][i]["seed"])
            self.assertEqual(job["result"],digest(encode(expected)))
            self.assertEqual(q.json(job["result"]),expected)

    def slow(self):
        proc = subprocess.Popen([sys.executable, "-c", CONTROLLER, str(self.root), SLOW])
        def stop():
            (self.root/"release").touch()
            proc.wait(timeout=12)
        self.addCleanup(stop)
        end = time.monotonic()+7
        while not (self.root/"ready").exists():
            self.assertIsNone(proc.poll())
            self.assertLess(time.monotonic(),end)
            time.sleep(.03)
        return proc

    def test_auto_renewal(self):
        q = self.start()
        proc = self.slow()
        reservation = q.last("reservation")["payload"]
        time.sleep(3.25)
        self.assertIsNone(q.claim("rival"))
        beats = [e["payload"]["expires"] for e in q.events("heartbeat") if e["payload"]["job"] == 2]
        self.assertGreaterEqual(len(beats),3)
        self.assertGreater(max(beats),reservation["expires"])
        self.assertLessEqual(max(beats),reservation["deadline"])
        (self.root/"release").touch()
        self.assertEqual(proc.wait(timeout=8),0)
        self.check_results(q,3)
        s = snapshot(q)
        self.assertEqual(s["measured_attempts"],3)
        self.assertGreater(s["measured_cpu"],0)
        self.assertGreater(s["peak_rss_bytes"],8*1024*1024)
        self.assertGreater(q.last("usage")["payload"]["wall_seconds"],3)
        self.assertIn(q.last("usage")["digest"], q.trace(q.last("result")["digest"]))

    def test_orphan_after_controller_kill(self):
        q = self.start()
        before = q.events("result")
        proc = self.slow()
        proc.kill()
        proc.wait(timeout=5)
        restarted = self.project(cls=Queue,create=False)
        time.sleep(3.25)
        self.assertIsNone(restarted.claim("rival"))
        self.assertEqual(restarted.spent(),30)
        (self.root/"release").touch()
        self.assertEqual(restarted.resume(), 1)
        self.assertEqual(restarted.events("result")[:2],before)
        self.assertEqual(restarted.last("failure")["payload"]["reason"],"lease_expired")
        self.assertEqual(snapshot(restarted)["measured_attempts"],3)
        self.check_results(restarted,4)

    def test_killed_worker(self):
        q = self.start()
        with patch.object(q,"command",return_value=[sys.executable,"-I","-c","import os;os._exit(17)"]):
            self.assertFalse(q.run_one())
        self.assertEqual(q.last("usage")["payload"]["exit_code"],17)
        self.assertEqual(q.last("failure")["payload"]["reason"],"infrastructure")
        self.assertEqual(q.drain(),1)
        self.check_results(q,4)

    def test_commit_boundary(self):
        q = self.start()
        code = """
import os,sys
from asrh.v2.queue import Queue
q=Queue(sys.argv[1],"demo")
record=q.record
def crash(kind,*args,**kwargs):
    key=record(kind,*args,**kwargs)
    if kind=="result" and sys.argv[2]=="inside":
        os._exit(21)
    return key
q.record=crash
if sys.argv[2]=="inside":
    q.run_one()
else:
    q.command=lambda a: sys.exit(30)
    q.resume()
    os._exit(22)
"""
        cmd = [sys.executable,"-c",code,str(self.root)]
        self.assertEqual(subprocess.run(cmd+["inside"],timeout=15).returncode,21)
        q.verify()
        self.assertEqual(len(q.events("result")),2)
        self.assertEqual(q.jobs()[2]["status"], "RESULT_READY")
        self.assertEqual(len(q.events("usage")),3)
        time.sleep(3.2)
        self.assertEqual(subprocess.run(cmd+["after"],timeout=15).returncode,22)
        reopened = self.project(cls=Queue, create=False)
        self.assertEqual(reopened.drain(),0)
        self.check_results(reopened,3)
