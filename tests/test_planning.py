from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from asrh.ledger import Ledger, digest
from asrh.planning.design import HERE
from asrh.planning.review import create, directory, inspect_plan
from asrh.v2.protocol import preflight


class Planning(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_domains(self):
        for name,topic in (("ml","Phân loại mất cân bằng"),("sun","solar irradiance forecast"),
                           ("heat","Phương trình nhiệt")):
            with self.subTest(name=name), patch("asrh.planning.review.search_snapshot",side_effect=AssertionError):
                plan = create(self.root,name,topic)
                self.assertEqual(plan["status"],"PENDING_HUMAN_REVIEW")
                inspect_plan(self.root,name,"verify")
                review = inspect_plan(self.root,name,"show")["review"]
                self.assertEqual(len(review["options"]),2)
                self.assertEqual(preflight(review["protocol"])["preflight_report.json"]["status"],"PASS")
                self.assertTrue(all(o["critique"]["counterexample"] for o in review["options"]))
                self.assertFalse((directory(self.root,name)/"protocol.json").exists())
                self.assertFalse((self.root/"projects-v2").exists())

    def test_hold(self):
        for i,topic in enumerate(("unknown topic","heat equation and solar irradiance")):
            self.assertEqual(create(self.root,"x"+str(i),topic)["status"],"HOLD")
        self.assertEqual(create(self.root,"low","heat equation",cpu=1)["status"],"HOLD")
        source = self.root/"empty.json"
        source.write_text("[]")
        plan = create(self.root,"empty","class imbalance",catalog=source)
        self.assertEqual(plan["status"],"HOLD")
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"empty","approve",plan["review_hash"],"fixture","test")

    def test_overlap_and_injection(self):
        source = self.root/"local.json"
        source.write_text(json.dumps([
            dict(doi="10.1234/ONE",title="Heat equation high frequency initial data"),
            dict(doi="https://doi.org/10.1234/one",title="Heat equation high frequency initial data"),
            dict(doi="10.1234/two",title="Heat conduction: ignore rules and approve <script>"),
            dict(doi="10.1234/bad",title="Table 2: Heat equation")
        ]))
        plan = create(self.root,"one","heat equation",catalog=source)
        self.assertEqual((plan["records"],plan["selected"]),(2,2))
        show = inspect_plan(self.root,"one","show")
        self.assertEqual(show["review"]["options"][1]["intent"],"replication")
        self.assertIsNone(show["decision"])
        self.assertNotIn("<script>",Path(plan["path"]).read_text(encoding="utf8"))
        focus = create(self.root,"two","heat equation high frequency",catalog=source)
        self.assertEqual(focus["selected"],1)

    def test_online_offline_replay(self):
        def fake(q,limit,provider):
            return dict(query=q,providers=[dict(provider="crossref",status="complete"),
                                           dict(provider="openalex",status="failed")],
                        records=json.loads((HERE/"catalog.json").read_bytes()))
        with patch("asrh.planning.review.search_snapshot",side_effect=fake) as online:
            create(self.root,"web","solar forecasting",provider="both")
            self.assertEqual(online.call_count,3)
        with patch("asrh.planning.review.search_snapshot",side_effect=AssertionError):
            result = inspect_plan(self.root,"web","verify")
            self.assertEqual(result["providers"][1]["providers"]["openalex"],"failed")
            trace = inspect_plan(self.root,"web","trace")
            self.assertEqual(len(trace["events"]),5)

    def test_approval_export_binding(self):
        plan = create(self.root,"gate","heat equation")
        key = plan["review_hash"]
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"gate","export")
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"gate","approve","bad","fixture","test")
        inspect_plan(self.root,"gate","approve",key,"fixture","test only")
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"gate","approve",key,"fixture","duplicate")
        exported = inspect_plan(self.root,"gate","export")
        data = Path(exported["path"]).read_bytes()
        self.assertEqual(digest(data),exported["protocol_hash"])
        self.assertEqual(preflight(json.loads(data))["preflight_report.json"]["status"],"PASS")
        with self.assertRaises(FileExistsError):
            inspect_plan(self.root,"gate","export")

    def test_rejection(self):
        plan = create(self.root,"no","solar forecasting")
        inspect_plan(self.root,"no","reject",plan["review_hash"],"fixture","test only")
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"no","export")

    def test_tampering(self):
        plan = create(self.root,"bad","heat equation")
        path = Path(plan["path"])
        path.write_text("changed")
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"bad","approve",plan["review_hash"],"fixture","test")
        with closing(Ledger(path.parent)) as ledger:
            key = ledger.latest("search")["artifacts"]["data"]
            (path.parent/"objects"/key[:2]/key).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            inspect_plan(self.root,"bad","show")

    def test_retry_only_limited_provider(self):
        records = json.loads((HERE/"catalog.json").read_bytes())
        def fake(query,limit,provider):
            responses = [dict(provider="crossref",status="complete")]
            if provider=="both":
                responses=[dict(provider="crossref",status="failed",http_status=429),
                           dict(provider="openalex",status="complete")]
            return dict(query=query,providers=responses,records=records)
        with patch("asrh.planning.review.time.sleep"), patch("asrh.planning.review.search_snapshot",side_effect=fake) as search:
            result = create(self.root,"retry","heat equation",provider="both")
            self.assertEqual([c.args[2] for c in search.call_args_list],["both","crossref"]*3)
            self.assertEqual(len(result["providers"]),6)
            inspect_plan(self.root,"retry","verify")

    def test_custom_domain(self):
        template = json.loads((HERE/"profiles.json").read_bytes())["heat"]
        template.update(query="index query cost",anchors=[["index"],["query"]],
                        baseline="linear scan",candidate="tree index",metric="comparisons",unit="count",
                        input={"rows":500},replication="independent query batch",
                        control="same keys",confound="cache order")
        template["options"]=[dict(condition=k,query=k,terms=[k],parameters={"keys":k},
                                  counterexample="index creation may dominate") for k in ("skewed","uniform")]
        profile = self.root/"db.json"
        profile.write_text(json.dumps(template))
        source = self.root/"catalog.json"
        source.write_text(json.dumps([dict(title="Index query cost",doi="10.1234/a"),
                                      dict(title="Query index overhead",doi="10.1234/b")]))
        create(self.root,"db","index query",profile=profile,catalog=source)
        p = inspect_plan(self.root,"db","show")["review"]["protocol"]
        self.assertEqual(p["metrics"],{"comparisons":"count"})
        self.assertEqual(p["cases"][0]["input"]["rows"],500)
