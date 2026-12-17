import time
from contextlib import closing

import test_v2
from asrh.v2.assurance import consume_fixture_ticket, verify_claim
from asrh.v2.demo import launch, demo
from asrh.v2.queue import Queue


class Science(test_v2.Fixture):
    def test_negative(self):
        self.p["baseline"] = 2
        result = launch(self.root, "negative", self.p, False)
        self.assertEqual(result["decision"], "NEGATIVE_RESULT")
        with closing(Queue(self.root, "negative")) as q:
            events = q.trace(q.last("decision")["digest"])
            self.assertEqual(sum(e["kind"] == "result" for e in events.values()), 3)

    def test_rmse(self):
        e = dict(metric="RMSE", unit="mm", delta=.86, uncertainty=[.45,1.29], sources=["fixture"],
                 population="synthetic", level="SIMULATION")
        correct = dict(e, direction="worse")
        self.assertEqual(verify_claim(correct, e), correct)
        for change in [dict(direction="improved"), dict(level="PHYSICAL_MEASUREMENT"),
                       dict(uncertainty=None), dict(unit="m"), dict(sources=[]), dict(delta=-.86)]:
            with self.assertRaises(ValueError):
                verify_claim({**correct, **change}, e)

    def test_replay(self):
        self.assertTrue(demo(self.root, "demo", test_v2.EXAMPLE)["matched"])

    def test_ticket(self):
        q = self.project()
        q.register(self.p)
        t = dict(project_id="demo", protocol_hash="test", candidate_hash="candidate",
                 data_version=1, budget=1, action="fixture_only", expiry=time.time()+60,
                 approval_identity="fixture")
        for k in t:
            with self.assertRaises(ValueError):
                consume_fixture_ticket(q, t, {**t,k:"changed"}, True)
        expired = dict(t, expiry=1)
        with self.assertRaises(ValueError):
            consume_fixture_ticket(q, expired, expired, True)
        with self.assertRaises(ValueError):
            consume_fixture_ticket(q, t, t, False)
        consume_fixture_ticket(q, t, t, True)
        with self.assertRaises(ValueError):
            consume_fixture_ticket(q, t, t, True)
