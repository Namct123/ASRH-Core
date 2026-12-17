import json
import threading
from contextlib import closing
from urllib.request import urlopen

import test_v2
from asrh.v2.extensions import advise, cad_plan, skills
from asrh.v2.queue import Queue
from asrh.v2.view import server, snapshot
from asrh.v2.report import build
from asrh.v2.demo import launch


class Interface(test_v2.Fixture):
    def test_skills(self):
        self.assertGreaterEqual(len(skills()),28)
        q = self.project()
        q.register(self.p)
        self.assertTrue(advise(q)["requires_human"])
        with self.assertRaises(ValueError):
            advise(q)
        self.assertEqual(q.stage,"PREFLIGHT")

    def test_cad(self):
        plan = cad_plan(json.loads(test_v2.EXAMPLE.with_name("tube.json").read_bytes()))
        self.assertEqual(plan["status"],"HOLD")
        self.assertFalse(plan["physics_verified"])

    def test_web(self):
        launch(self.root, "demo", self.p, False)
        with closing(Queue(self.root,"demo")) as q, server(self.root,"demo",0) as http:
            thread = threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{http.server_port}/api/status",timeout=5) as r:
                    actual = json.load(r)
                cli = snapshot(q)
                for k in ("completed","stage","integrity","metrics"):
                    self.assertEqual(actual[k],cli[k])
            finally:
                http.shutdown()
                thread.join()
            self.assertEqual(build(q,False)["pdf"],"NOT_RUN")
            q.verify()

    def test_report_interrupted(self):
        from unittest.mock import patch
        launch(self.root,"demo",self.p,False)
        with closing(Queue(self.root,"demo")) as q:
            with patch("asrh.v2.report.shutil.which",return_value="fixture"), patch("subprocess.run",side_effect=OSError):
                with self.assertRaises(OSError):
                    build(q)
            self.assertFalse(q.events("report"))
            build(q,False)
            q.verify()
