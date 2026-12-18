import ast
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asrh.ledger import Ledger
from asrh.quality.cli import root_for, run, verify
from asrh.quality.fixtures import calculate, scenarios
from asrh.quality.reviewer import review
from asrh.quality.scoring import compare, metrics, score


class BrokenModel:
    def __init__(self, folder):
        self.info = dict(weights=str(folder), family=str(folder))

    def predict(self, *args):
        raise RuntimeError("unavailable")


class Quality(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root_for(Path(temp.name), "sample")

    def test_protocol(self):
        dev, final = scenarios("development"), scenarios("evaluation")
        self.assertEqual([len(dev), len(final)], [72, 144])
        self.assertFalse({c["group"] for c in dev} & {c["group"] for c in final})
        self.assertEqual(len({c["id"] for c in dev + final}), 216)
        for c in dev + final:
            self.assertEqual(set(c["packet"]), {"claim", "refs", "documents"})
        with self.assertRaises(ValueError):
            calculate(ast.parse("print(1)", mode="eval").body)

    def test_strict_repair(self):
        cases = scenarios("development")
        fault = next(c for c in cases if c["gold"]["kind"] == "quantity")
        pred = review(fault["packet"], [])
        self.assertTrue(score(fault, pred)["critique"])
        self.assertTrue(score(fault, pred)["correct"])
        self.assertTrue(score(fault, dict(pred, refs=[]))["unsafe"])
        valid = next(c for c in cases if c["gold"]["kind"] == "exact")
        self.assertTrue(score(valid, pred)["harmful_edit"])
        self.assertIsNone(metrics([])["exact_repair"]["rate"])

    def test_archived_failure(self):
        with patch("asrh.quality.cli.nli.Classifier", BrokenModel):
            with self.assertRaises(ValueError):
                run(self.root, "panel", "development", ["one", "one"])
            run(self.root, "panel", "development", ["one", "two"])
        result = verify(self.root)
        self.assertTrue(result["decision_replay"])
        self.assertGreater(result["overall"]["failures"], 0)
        for row in result["cases"]:
            if row["actual"] == "failed":
                self.assertFalse(row["correct"] or row["detected"])

    def test_pairs(self):
        a = run(self.root, "claims", "development")
        self.assertTrue(compare(a, verify(self.root))["identical"])
        rows = a["cases"]
        flipped = [dict(r, correct=not r["correct"]) for r in reversed(rows)]
        change = compare(a, dict(a, cases=flipped))["overall"]
        self.assertEqual(len(change["regressions"]), a["overall"]["correct"]["count"])
        self.assertGreater(len(change["gains"]), 0)
        for mutation in (dict(split="evaluation"), dict(scoring="other"), dict(fixtures="other")):
            with self.assertRaises(ValueError):
                compare(a, dict(a, protocol={**a["protocol"], **mutation}))
        with self.assertRaises(ValueError):
            compare(a, dict(a, cases=rows[:-1]))
        with self.assertRaises(FileExistsError):
            run(self.root, "claims", "development")
        with patch("asrh.quality.cli.source", return_value={}):
            self.assertFalse(verify(self.root)["decision_replay"])

    def test_tamper(self):
        run(self.root, "claims", "development")
        path = self.root / "report.json"
        data = path.read_bytes()
        path.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            verify(self.root)
        path.write_bytes(data)
        with closing(Ledger(self.root)) as ledger:
            key = ledger.events()[2]["payload"]["artifacts"]["data"]
        (self.root / "objects" / key[:2] / key).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            verify(self.root)
