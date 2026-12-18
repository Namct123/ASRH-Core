import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from asrh.planning.revision import refine
from asrh.planning.review import directory, inspect_plan


class RevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Path(tmp.name).resolve()
        self.paths = [self.w / name for name in ("a.txt", "b.txt")]
        self.first = "A faster method reduced latency by 0.87 milliseconds."
        self.second = "The measurements were paired."
        self.paths[0].write_text("Intro.\f" + self.first, encoding="utf8")
        self.paths[1].write_text(self.second, encoding="utf8")
        self.brief = dict(topic="Latency", control="Matched hardware", claims=[
            dict(text=self.first, refs=["D1P2"]), dict(text=self.second, refs=["D2"])],
            proposal=dict(baseline="linear", candidate="binary", metric="query time",
                          unit="ms", condition="cold cache", hypothesis="Binary beats linear.",
                          replication="queries", falsifier="No significant difference"))
        self.root = directory(self.w, "revised")

    def start(self, objective="lower"):
        path = self.w/"brief.json"
        path.write_text(json.dumps(self.brief), encoding="utf8")
        refine(self.w, "revised", brief_path=path, paths=self.paths, objective=objective,
               replication="Independent workloads")
        return inspect_plan(self.w, "revised", "show")["review"]

    def test_offline_reconstruction(self):
        review = self.start()
        self.assertEqual(review["status"], "PENDING_HUMAN_REVIEW")
        self.assertIn("< 0", review["protocol"]["hypothesis"])
        self.assertIn("above", review["options"][0]["falsifier"])
        self.assertIn("non_significance_is_not_falsification",
                      review["evolution"]["result"]["second_pass"]["original_critique"])
        for path in self.paths:
            path.unlink()
        with patch("socket.create_connection", side_effect=AssertionError):
            self.assertIsNone(inspect_plan(self.w, "revised", "verify")["decision"])
        with self.assertRaisesRegex(ValueError, "Human approval"):
            inspect_plan(self.w, "revised", "export")

    def test_decimal_repair(self):
        self.brief["claims"][0]["text"] = self.first.replace("0.87", "8.7")
        review = self.start()
        row = review["citations"]["result"]["passages"][0]
        self.assertEqual(row["status"], "conflict")
        self.assertEqual(row["revision"]["text"], self.first)
        self.assertEqual(review["evolution"]["result"]["second_pass"]["corrected"], [1])

    def test_negation(self):
        self.brief["claims"][1]["text"] = "The measurements were not paired."
        review = self.start()
        self.assertEqual(review["evolution"]["result"]["second_pass"]["checks"], ["verbatim"]*2)

    def test_conflicting_sources(self):
        self.paths[1].write_text(self.second + " " + self.first.replace("0.87", "0.5"), encoding="utf8")
        review = self.start()
        self.assertEqual(review["status"], "HOLD")
        self.assertEqual(review["citations"]["result"]["passages"][0]["action"], "withdraw")

    def test_wrong_page(self):
        self.brief["claims"][0]["refs"] = ["D1P1"]
        review = self.start()
        row = review["citations"]["result"]["passages"][0]
        self.assertEqual(row["revision"]["refs"], ["D1P2"])

    def test_missing_and_invented(self):
        self.brief["claims"].extend([dict(text=self.first), dict(text=self.second, refs=["D9"])])
        review = self.start()
        self.assertEqual(review["status"], "HOLD")
        self.assertEqual(review["evolution"]["result"]["second_pass"]["unresolved"], [3, 4])

    def test_fragment_is_not_quote(self):
        self.brief["claims"][0]["text"] += " Latency by 0.87 milliseconds."
        review = self.start()
        self.assertEqual(review["status"], "HOLD")
        self.assertEqual(review["gap"]["result"]["total_sentences"], 3)

    def test_overlap(self):
        self.paths[0].write_text("A linear and binary comparison in cold cache.\f"+self.first, encoding="utf8")
        review = self.start()
        self.assertEqual(review["gap"]["result"]["overlap_risk"], "flagged")
        self.assertEqual(review["status"], "HOLD")

    def test_no_direction(self):
        self.assertEqual(self.start(None)["status"], "HOLD")

    def test_tampered_copy(self):
        self.start()
        for name in ("citation-audit.json", "gap.json", "evolution.json"):
            path = self.root/name
            raw = path.read_bytes()
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "Analysis copy"):
                inspect_plan(self.w, "revised", "verify")
            path.write_bytes(raw)

    def test_new_identity_required(self):
        self.start()
        with self.assertRaises(FileExistsError):
            self.start()

    def test_metric_spacing_and_direction(self):
        self.brief["proposal"].update(hypothesis="Binary reduces query time vs linear",
                                      falsifier="Upper interval for query time")
        plan = self.start("higher")
        decisions = plan["evolution"]["result"]
        self.assertIn("check_effect_direction", decisions["issues"])
        self.assertNotIn("original_falsifier_missing_metric", decisions["second_pass"]["original_critique"])
        self.assertEqual(plan["status"], "HOLD")

    def test_reader_cannot_promote_paraphrase(self):
        path = self.w/"brief.json"
        self.brief["claims"].append(dict(text="This faster method improved latency.", refs=["D1P2"]))
        path.write_text(json.dumps(self.brief), encoding="utf8")

        def reader(call, model, receipt, *, schema, options):
            self.assertEqual(set(call["context"]), {"claim", "passages"})
            citation = next(iter(call["context"]["passages"]))
            response = dict(citation=citation, verdict="supports", reason="Similar terms")
            receipt.update(raw_output=json.dumps(response), model_digest="a"*64,
                           response_schema=schema, options=options, done_reason="stop", resolved_model=model)

        with patch("asrh.workflows.ollama.respond", side_effect=reader) as agent:
            refine(self.w, "revised", brief_path=path, paths=self.paths,
                   model="fixture", objective="lower", replication="Workloads")
            self.assertEqual(agent.call_count, 1)
        with patch("asrh.workflows.ollama.respond", side_effect=AssertionError):
            self.assertEqual(inspect_plan(self.w, "revised", "verify")["status"], "HOLD")
            review = inspect_plan(self.w, "revised", "show")["review"]
            row = review["citations"]["result"]["passages"][-1]
            self.assertEqual(row["advisory"]["verdict"], "supports")
            self.assertEqual(row["status"], "inconclusive")
