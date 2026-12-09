from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asrh.workflows.ledger import Ledger, digest, encode
from asrh.workflows.local_test import _score_rows, execute, raw_result, trace_result
from asrh.workflows.study import record


WORKER = """
import json, os, sys
from pathlib import Path
assert 'ASRH_LOCAL_TEST_SECRET' not in os.environ
stage, source, *args = sys.argv[1:]
if stage == 'fit':
    assert not Path('model.json').exists()
    assert Path(source).read_bytes() == b'train'
    output = {'fitted': True}
else:
    assert Path(source).read_bytes() == b'eval'
    assert json.loads(Path(args[0]).read_bytes()) == {'fitted': True}
    output = {'holdout': [[10, 1, 0, 1, 10, 10], [20, 1, 1, 0, 10, 10]]}
print(json.dumps(output))
"""


class LocalExperiment(unittest.TestCase):
    def test_convergence_checks_the_frozen_ratio_and_marks_exact_pair_as_inconclusive(self):
        config = {"method": "simulation-convergence", "cases": {"holdout": 1}, "unit": "K",
                  "refinement_ratio": 2, "min_order": 1, "min_improvement": [1, 10]}
        coarse = _score_rows(b'{"holdout":[[1,10,10.2,10.1]]}', config)["holdout"]
        self.assertTrue(coarse["virtual"])
        self.assertTrue(coarse["threshold_met"])
        self.assertEqual(coarse["observed_order"], 1.0)
        exact = _score_rows(b'{"holdout":[[1,10,10,10]]}', config)["holdout"]
        self.assertTrue(exact["inconclusive"])
        self.assertFalse(exact["threshold_met"])

    def test_observational_counts_missing_and_excluded_rows_without_imputation(self):
        config = {"method": "observational-mean", "cases": {"holdout": 4}, "unit": "mm", "groups": ["A", "B"]}
        raw = b'{"holdout":[[1,"A",10],[2,"A",null],[3,"B",13],[4,"other",99]]}'
        result = _score_rows(raw, config)["holdout"]
        self.assertEqual(result["groups"]["A"], {"count": 1, "missing": 1, "mean": 10.0})
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(result["difference"], 3.0)
        self.assertTrue(_score_rows(raw.replace(b'13', b'null'), config)["holdout"]["inconclusive"])

    def test_numeric_methods_replay_and_apply_frozen_threshold_in_declared_unit(self):
        for method, unit, direction, rows, floor, improvement, verdict in (
            ("regression-mae", "m", None, [[1, 10, 10.2, 10.1], [2, 20, 20.4, 20.3]],
             [1, 10], 0.1, "supported"),
            ("paired-mean", "ms", "minimize", [[1, 10, 12], [2, 10, 11]],
             [1, 1], -1.5, "falsified"),
            ("paired-mean", "events/s", "maximize", [[1, 10, 12], [2, 10, 11]],
             [3, 2], 1.5, "supported"),
        ):
            with self.subTest(method=method, direction=direction), tempfile.TemporaryDirectory() as folder, closing(
                Ledger(folder, create=True)
            ) as ledger:
                root = Path(folder)
                paths = {role: root / f"{role}.txt" for role in ("worker", "train", "evaluation")}
                paths["train"].write_bytes(b"fit fixture")
                paths["evaluation"].write_bytes(b"evaluation fixture")
                config = {"method": method, "unit": unit, "train_sha256": digest(b"fit fixture"),
                          "evaluation_sha256": digest(b"evaluation fixture"), "cases": {"holdout": 2},
                          "primary": "holdout", "min_improvement": floor, "timeout_seconds": 10}
                if direction:
                    config["direction"] = direction
                record(ledger, {"kind": "protocol", "actor": "test", "question": "Check a frozen numeric rule",
                                "design": "Known answer", "unit_of_analysis": "fixture row",
                                "data_sources": ["fixture"], "decision_criteria": ["fixed floor"],
                                "freeze_points": ["before worker"], "local_test": config})
                paths["worker"].write_text(
                    f'import json, sys\nprint(json.dumps({{}} if sys.argv[1] == "fit" else {{"holdout": {rows!r}}}))\n',
                    encoding="utf-8")
                result = execute(ledger, paths=paths)
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["metrics"]["holdout"]["improvement"], improvement)
                self.assertEqual(result["metrics"]["holdout"]["unit"], unit)
                self.assertTrue(execute(ledger, original=result["event"])["byte_identical"])
                self.assertEqual(digest(raw_result(ledger, result["event"])), result["raw_sha256"])

    def test_failed_attempt_then_replay_from_ledger_and_audit_metrics(self):
        with tempfile.TemporaryDirectory() as folder, closing(Ledger(folder, create=True)) as ledger:
            root = Path(folder)
            paths = {role: root / f"{role}.txt" for role in ("worker", "train", "evaluation")}
            paths["train"].write_bytes(b"train")
            paths["evaluation"].write_bytes(b"eval")
            record(ledger, {"kind": "protocol", "actor": "test", "question": "Check paired score",
                            "design": "Known answer fixture", "unit_of_analysis": "rows",
                            "data_sources": ["fixture"], "decision_criteria": ["positive"],
                            "freeze_points": ["inputs first"], "local_test": {
                                "train_sha256": digest(b"train").upper(), "evaluation_sha256": digest(b"eval"),
                                "cases": {"holdout": 2}, "primary": "holdout", "coverage": [1, 2],
                                "min_improvement": [1, 100], "timeout_seconds": 10,
                            }})
            paths["worker"].write_text("raise ValueError('worker fixture')", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Local fit failed"):
                execute(ledger, paths=paths)
            failed = ledger.events()[-1]
            self.assertEqual(ledger.json(failed["payload"]["artifacts"]["attachment"])["stage"], "fit")
            paths["worker"].write_text(WORKER, encoding="utf-8")
            with patch.dict("os.environ", {"ASRH_LOCAL_TEST_SECRET": "outside worker"}):
                result = execute(ledger, paths=paths)
            self.assertEqual(result["verdict"], "supported")
            self.assertEqual(result["metrics"]["holdout"]["baseline_errors"], 1)
            self.assertEqual(result["metrics"]["holdout"]["candidate_errors"], 0)
            with self.assertRaisesRegex(ValueError, "already has a result"):
                execute(ledger, paths=paths)
            for path in paths.values():
                path.unlink()
            replay = execute(ledger, original=result["event"])
            self.assertTrue(replay["byte_identical"])
            chain = trace_result(ledger, replay["event"])
            self.assertIn(result["events"]["raw"], {row["digest"] for row in chain["events"]})
            self.assertEqual(digest(raw_result(ledger, result["event"])), result["raw_sha256"])
            receipt = {key: value for key, value in result.items() if key not in ("event", "protocol")}
            receipt["verdict"] = "falsified"
            original_doc = next(row["record"] for row in chain["events"] if row["digest"] == result["event"])
            with self.assertRaisesRegex(ValueError, "does not match archived execution"):
                record(ledger, original_doc, attachment=encode(receipt))
            ledger.audit()
