from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import subprocess
import sys
from unittest.mock import patch

import test_v2
from asrh.v2.queue import Queue, simulate


class Execution(test_v2.Fixture):
    def start(self):
        s = self.project(cls=Queue)
        s.register(self.p)
        s.move("PROTOCOL_LOCKED")
        s.move("DEVELOPMENT")
        return s

    def test_late_duplicate(self):
        s = self.start()
        s.clock = lambda: 1
        a = s.claim()
        self.assertTrue(s.heartbeat(a))
        for _ in range(2):
            b = s.claim()
            self.assertTrue(s.submit(b, simulate(b.request)))
        s.clock = lambda: 5
        b = s.claim()
        self.assertEqual(a.job, b.job)
        self.assertTrue(s.submit(b, simulate(b.request)))
        self.assertFalse(s.submit(a, []))
        self.assertFalse(s.submit(b, []))
        self.assertEqual(len(s.events("result")), 3)
        self.assertEqual(len(s.events("failure")), 1)
        s.verify()

    def test_concurrent(self):
        self.p["budget"]["cpu"] = 15
        s = self.start()
        a = s.claim()
        s.submit(a, failure="interrupted")
        def take(i):
            with closing(Queue(self.root, "demo")) as q:
                return q.claim(str(i))
        with ThreadPoolExecutor(5) as pool:
            attempts = list(pool.map(take, range(5)))
        self.assertEqual(len({a.job for a in attempts if a}), 2)
        self.assertEqual(s.spent(), 15)
        for item in filter(None, attempts):
            self.assertTrue(s.submit(item, simulate(item.request)))
        self.assertFalse(s.claim())
        self.assertEqual(s.stage, "HOLD")

    def test_scientific(self):
        s = self.start()
        self.assertFalse(s.submit(s.claim(), []))
        self.assertFalse(s.claim())
        self.assertEqual(s.stage, "FAILED")
        self.assertTrue(s.events("invalid"))

    def test_cancel(self):
        s = self.start()
        a = s.claim()
        s.move("ARCHIVED")
        self.assertFalse(s.submit(a, simulate(a.request)))

    def test_timeout(self):
        s = self.start()
        with patch.object(s, "command", return_value=[sys.executable,"-I","-c","import time; time.sleep(10)"]):
            self.assertFalse(s.run_one())
        self.assertEqual(s.last("failure")["payload"]["reason"], "timeout")

    def test_checkpoint(self):
        s = self.start()
        a = s.claim()
        key = s.checkpoint(a, simulate(a.request, True))
        s.submit(a, failure="interrupted")
        other = self.project(cls=Queue, create=False)
        self.assertEqual(other.drain(), 3)
        self.assertEqual(other.spent(), 20)
        path = other.root / "objects" / key[:2] / key
        path.write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            other.verify()
        path.unlink()
        with self.assertRaises(ValueError):
            s.drain()

    def test_kill_storage(self):
        s = self.start()
        code = """import os,sys
from asrh.v2.queue import Queue
s=Queue(sys.argv[1],'demo')
with s.transaction():
    s.sql("UPDATE jobs SET tries=100")
    os._exit(7)
"""
        self.assertEqual(subprocess.run([sys.executable, "-c", code, str(self.root)]).returncode, 7)
        self.assertEqual(s.spent(), 0)
        a = s.claim()
        with patch.object(s, "put", side_effect=OSError):
            with self.assertRaises(OSError):
                s.submit(a, simulate(a.request))
        self.assertTrue(s.submit(a, simulate(a.request)))

    def test_mutation(self):
        s = self.start()
        key = s.last("project")["payload"]["artifacts"]["protocol"]
        (s.root / "objects" / key[:2] / key).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            s.claim()

    def test_projected_state(self):
        s = self.start()
        a = s.claim()
        s.submit(a,simulate(a.request))
        with s.transaction():
            s.sql("UPDATE jobs SET tries=0")
        with self.assertRaises(ValueError):
            s.verify()

    def test_environment(self):
        s = self.start()
        with patch("asrh.v2.store.environment",return_value={}):
            with self.assertRaises(ValueError):
                s.claim()
        self.assertFalse(s.events("reservation"))

    def test_heartbeat_lost_at_deadline(self):
        q = self.start()
        q.clock = lambda: 100
        a = q.claim()
        q.clock = lambda: 102
        self.assertTrue(q.heartbeat(a))
        q.clock = lambda: 105
        self.assertFalse(q.heartbeat(a))
        self.assertFalse(q.submit(a, failure="interrupted"))
        self.assertEqual(q.last("failure")["payload"]["reason"],"timeout")
        self.assertEqual(q.stage,"FAILED")
        self.assertFalse(q.submit(a, failure="interrupted"))
        self.assertEqual(len(q.events("failure")),1)
