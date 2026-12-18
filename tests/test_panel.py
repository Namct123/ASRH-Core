import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from asrh.planning.challenge import challenge
from asrh.planning.nli import consensus, validate_panel
from asrh.planning.panel import anchored, rank
from asrh.planning.review import directory, inspect_plan
from asrh.planning.revision import refine


class Fixture:
    def __init__(self, name):
        self.info = dict(family=name, weights=name*64)

    def predict(self, premise, claim):
        if self.info["family"] == "f":
            raise TimeoutError()
        if claim == premise:
            return dict(entailment=.95, neutral=.04, contradiction=.01)
        if "vacuum" in premise and "vacuum" in claim:
            return dict(entailment=.01, neutral=.04, contradiction=.95)
        return dict(entailment=.01, neutral=.95, contradiction=.04)


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Path(tmp.name).resolve()
        self.paths = [self.w/"a.txt", self.w/"b.txt"]
        self.sentences = ["Sound cannot propagate in vacuum.", "Air carries pressure waves."]
        for path, text in zip(self.paths, self.sentences):
            path.write_text(text, encoding="utf8")
        self.brief = dict(topic="Acoustic model", control="Same sensors",
                          proposal=dict(baseline="first", candidate="second", condition="quiet",
                                        metric="error", unit="m", hypothesis="Second beats first.",
                                        replication="scene", falsifier="No difference"),
                          claims=[dict(text=self.sentences[0], refs=["D2"]),
                                  dict(text=self.sentences[1], refs=["D1"])])
        self.root = directory(self.w, "panel")

    def run_panel(self, rounds=3, models=("a", "b")):
        path = self.w/"brief.json"
        path.write_text(json.dumps(self.brief), encoding="utf8")
        refine(self.w, "source", brief_path=path, paths=self.paths, objective="lower", replication="scene")
        with patch("asrh.planning.challenge.Classifier", Fixture):
            challenge(self.w, "panel", ["source"], models, rounds)
        return inspect_plan(self.w, "panel", "show")["review"]["analyses"]["source"]

    def test_multi_round_offline_and_gate(self):
        result = self.run_panel()
        self.assertEqual(len(result["history"]), 3)
        self.assertEqual(result["counts"], {"supported_signal": 2})
        self.assertEqual(result["stop"], "stable")
        self.root.with_name("source").rename(self.root.with_name("archived"))
        for path in self.paths:
            path.unlink()
        with patch("asrh.planning.challenge.Classifier", side_effect=AssertionError):
            report = inspect_plan(self.w, "panel", "verify")
        self.assertIsNone(report["decision"])
        for action in ("approve", "export"):
            with self.assertRaises(ValueError):
                inspect_plan(self.w, "panel", action, report["review_hash"], "tester", "example")

    def test_limit(self):
        self.assertEqual(self.run_panel(1)["stop"], "round_limit")

    def test_unavailable_model(self):
        result = self.run_panel(models=("a", "f"))
        self.assertEqual(result["stop"], "model_failure")
        self.assertIn("incomplete_panel", result["risks"])
        self.assertTrue(any(v["votes"][1]["error"] == "TimeoutError" for v in result["pairs"].values()))

    def test_outside_citation(self):
        self.brief["claims"] = [dict(text="Sound can propagate through vacuum.", refs=["D2"])]
        result = self.run_panel()
        step = result["history"][0]
        self.assertEqual(step["edit"]["reason"], "counterquote")
        self.assertEqual(step["edit"]["after"]["refs"], ["D1P1"])
        self.assertIn("counterquote_requires_review", result["risks"])

    def test_no_keyword_shortcut(self):
        self.assertFalse(anchored("Sound waves can travel in vacuum.", "Air carries sound waves."))

    def test_tamper(self):
        self.run_panel()
        (self.root/"ranking.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Ranking copy"):
            inspect_plan(self.w, "panel", "verify")

    def test_aliases(self):
        a, b = Fixture("a").info, Fixture("b").info
        for key in ("weights", "family"):
            with self.assertRaises(ValueError):
                validate_panel([a, dict(b, **{key:a[key]})])

    def test_disagreement_and_threshold(self):
        models = [Fixture("a").info, Fixture("b").info]
        votes = [dict(weights=m["weights"], scores=dict(entailment=.78, neutral=.22, contradiction=0))
                 for m in models]
        self.assertEqual(consensus(models, votes), "uncertain")
        votes[0]["scores"] = dict(entailment=0, neutral=0, contradiction=1)
        self.assertEqual(consensus(models, votes), "disagree")
        votes[0]["scores"]["neutral"] = 1
        with self.assertRaises(ValueError):
            consensus(models, votes)

    def test_ranking_ties(self):
        sources = {k:dict(review_hash=k, risk="unknown", claims=[{}]) for k in ("z","a","b")}
        results = {k:dict(counts={}, hypothesis=dict(status="unresolved"), risks=["check"],
                          history=[dict(claims=[dict(text="Same", status="unresolved")])])
                   for k in sources}
        r = rank(sources, results, {})["result"]
        self.assertEqual(r["ranking"], [["a","b","z"]])
        self.assertEqual(len(r["comparisons"]), 3)
        prefs = {k:dict(value=3, cost=1 if k=="z" else 4, feasibility=3) for k in sources}
        self.assertEqual(rank(sources, results, prefs)["result"]["ranking"], [["z"],["a","b"]])

        results["b"]["history"][0]["claims"] = [dict(text="Repeated", status="supported_signal")]*3
        self.assertEqual(rank(sources, results, {})["result"]["criteria"]["b"]["distinct_supported"], 1)
