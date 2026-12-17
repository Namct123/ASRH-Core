"""Schema-2 known answers and trusted-worker integration."""
import json

import test_v2
from asrh.ledger import digest
from asrh.v2.assurance import analyze
from asrh.v2.demo import demo, replay
from asrh.v2.experiment import strict_json, valid_output
from asrh.v2.inference import permutation, statistics
from asrh.v2.protocol import preflight
from asrh.v2.queue import Queue
from asrh.v2.report import build
from asrh.v2.view import snapshot, page

ROOT = test_v2.EXAMPLE.parents[1] / "p21"


def protocol(name):
    return json.loads((ROOT / (name+".json")).read_bytes())


class Experiment(test_v2.Fixture):
    def start(self, source):
        q = self.project(cls=Queue)
        p = protocol("ml")
        p["cases"] = p["cases"][:3]
        p["synthetic"] = False
        q.register(p,source=source)
        q.move("PROTOCOL_LOCKED")
        q.move("DEVELOPMENT")
        return q

    def test_paired_known_answer(self):
        p = protocol("ml")
        rows = [dict(id=c["id"],metric="error",unit="fraction",baseline=2,candidate=1)
                for c in p["cases"]]
        s = statistics(p,rows)
        self.assertEqual(s["ci"],[-1,-1])
        self.assertEqual(s["effect"],-1)
        self.assertEqual(s["p_value"],1/256)
        self.assertTrue(s["reject_null"])
        self.assertEqual(s["decision"],"PASS")
        p["analysis"]["alternative"] = "greater"
        self.assertEqual(statistics(p,rows)["decision"],"NEGATIVE_RESULT")
        p["analysis"]["alternative"] = "two-sided"
        self.assertEqual(statistics(p,rows)["p_value"],2/256)
        with self.assertRaises(ValueError):
            statistics(p,rows[:-1])

    def test_independent_known_answer(self):
        plan = protocol("solar")["analysis"]
        self.assertEqual(permutation([1,2],[3,4],plan)["p_value"],2/6)
        plan["alternative"] = "greater"
        self.assertEqual(permutation([1,2],[3,4,5],plan)["p_value"],1/10)
        self.assertEqual(permutation([1,1],[1,1],plan)["p_value"],1)

    def test_monte_carlo(self):
        plan = dict(protocol("ml")["analysis"],permutations=2000)
        a = permutation([1]*30,[0]*30,plan)
        self.assertEqual(a,permutation([1]*30,[0]*30,plan))
        self.assertEqual(a["p_value"],(a["extreme"]+1)/2001)

    def test_protocol_rejections(self):
        p = protocol("solar")
        for bad in [dict(stage="sealed"),dict(metrics={}),dict(analysis={}),
                    dict(cases=p["cases"][:3]),dict(worker="arbitrary"),
                    dict(cases=p["cases"]*2),dict(analysis=dict(p["analysis"],alpha=True)),
                    dict(analysis=dict(p["analysis"],missing="ignore"))]:
            self.assertEqual(preflight({**p, **bad})["preflight_report.json"]["status"],
                             "PROTOCOL_UNSATISFIABLE")

    def test_invalid_measurements(self):
        p = protocol("ml")
        row = dict(id="ml-1",metric="error",unit="fraction",baseline=1,candidate=1)
        for bad in [dict(id="x"),dict(unit="mm"),dict(baseline=None),dict(candidate=True),
                    dict(candidate=float("nan")),dict(p_value=0),dict(metric="other")]:
            self.assertFalse(valid_output(p,0,{**row,**bad}))
        for text in ('{"x":1,"x":2}', '{"x":NaN}'):
            with self.assertRaises(ValueError):
                strict_json(text)

    def test_explicit_trust_and_source_integrity(self):
        source = (ROOT/"ml.py").read_bytes()
        q = self.start(source)
        with self.assertRaisesRegex(ValueError,"trusted-python"):
            q.drain()
        self.assertEqual(q.spent(),0)
        key = digest(source)
        (q.root/"objects"/key[:2]/key).write_bytes(b"changed")
        q.trusted_python = True
        with self.assertRaises(ValueError):
            q.run_one()
        self.assertFalse(q.events("reservation"))

    def test_invalid_output_retained(self):
        q = self.start(b'print("not JSON")')
        q.trusted_python = True
        self.assertEqual(q.drain(),0)
        self.assertEqual(q.stage,"FAILED")
        self.assertEqual(q.last("failure")["payload"]["reason"],"scientific")
        key = q.last("worker_output")["payload"]["artifacts"]["stdout"]
        self.assertEqual(q.get(key).strip(),b"not JSON")
        self.assertFalse(q.events("decision"))

    def test_local_data_trace_and_report(self):
        q = self.start((ROOT/"ml.py").read_bytes())
        q.trusted_python = True
        self.assertEqual(q.drain(1),1)
        with self.assertRaises(ValueError):
            analyze(q)
        self.assertEqual(q.resume(),2)
        d = analyze(q)
        trace = q.trace(d["digest"])
        self.assertEqual(sum(e["kind"]=="worker_output" for e in trace.values()),3)
        self.assertEqual(q.last("claim")["payload"]["level"],"EXPLORATORY")
        self.assertIn("LOCAL DEVELOPMENT",page(snapshot(q)))
        self.assertEqual(build(q,False)["pdf"],"NOT_RUN")
        with q.transaction():
            q.record("decision","PASS",parents=[q.last("claim")["digest"]],alpha=.05,
                     p_value=-1,reject_null=True)
        with self.assertRaisesRegex(ValueError,"Statistical"):
            q.verify()

    def test_multiple_domains_replay(self):
        for name in ("ml","solar","compression"):
            with self.subTest(name=name):
                source = (ROOT/(name+".py")).read_bytes()
                result = demo(self.root,name,ROOT/(name+".json"),source,True)
                self.assertTrue(result["matched"])
                q = self.project(name,Queue,False)
                self.assertEqual(result["statistics"]["permutations"],924 if name=="solar" else 256)
                with self.assertRaises(ValueError):
                    replay(q.root/"manifest.json")
                with self.assertRaises(ValueError):
                    replay(q.root/"manifest.json",True,source+b"#change")
                q.verify()
