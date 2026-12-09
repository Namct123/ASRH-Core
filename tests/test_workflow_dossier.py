from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asrh.workflows import research
from asrh.workflows.ledger import Ledger, digest
from asrh.workflows.local_test import execute
from asrh.workflows.study import record


ROOT = Path(__file__).resolve().parents[1]


class Dossier(unittest.TestCase):
    def reopen(self, folder):
        command = [sys.executable, "-m", "asrh", "--workspace", str(folder), "research", "reopen", "--trace"]
        output = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, timeout=20)
        return json.loads(output.stdout)

    def test_missing_sources_traces_the_empty_search_without_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            with closing(Ledger(folder, create=True)) as ledger:
                brief = research.init(ledger, "Sparse literature", "general", "Offline", "")["digest"]
                search = research.collect_local(ledger, query="unmatched terms")["digest"]
            restored = self.reopen(folder)
            self.assertEqual(restored["next"]["code"], "needs_sources")
            self.assertEqual(restored["trace"]["root"], search)
            self.assertEqual({row["digest"] for row in restored["trace"]["events"]}, {brief, search})
            self.assertEqual(restored["journal_head"], search)
            archive = restored["trace"]["events"][-1]["artifact_paths"]["snapshot"]
            self.assertEqual(json.loads(Path(archive).read_bytes())["records"], [])
            self.assertEqual(self.reopen(folder), restored)
            note = Path(folder) / "note.md"
            note.write_text("Study methods", encoding="utf-8")
            with closing(Ledger(folder)) as ledger:
                evidence = research.attach(ledger, note, "Fixture", "Methods", "source-note")["digest"]
                request = research.prepare(ledger, "ideate", materials=[evidence])["request"]
            resumed = self.reopen(folder)
            self.assertEqual(resumed["next"]["code"], "model_request_pending")
            self.assertEqual(resumed["trace"]["root"], request)

    def test_conflicting_passage_traces_to_original_source_after_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "original.txt"
            text = "The reference solution assumes a closed boundary."
            path.write_text(text, encoding="utf-8")
            with closing(Ledger(folder, create=True)) as ledger:
                research.init(ledger, "Boundary conditions", "simulation", "Offline", "")
                source = research.add_full_text(ledger, path, "Fixture", "v1")
                search = research.collect_local(ledger, query="closed boundary", include_full_text=True)
                request = research.prepare(ledger, "ideate", searches=[search["digest"]])

                def item(stage, candidate):
                    return {"id": candidate, "source_ids": ["S1"],
                            **{field: "Fixture" for field in research.FIELDS[stage]}}

                ideas = research.submit(ledger, request["request"],
                                        {"items": [item("ideate", "H1"), item("ideate", "H2")]}, "fixture")["event"]
                request = research.prepare(ledger, "critique", previous=ideas)
                critique = research.submit(ledger, request["request"], {"items": [
                    {**item("critique", "H1"), "verdict": "test"}, {**item("critique", "H2"), "verdict": "drop"},
                ]}, "fixture")["event"]
                request = research.prepare(ledger, "plan", previous=critique, candidate="H1")
                draft = {field: "Proposed design" for field in research.FIELDS["plan"]}
                draft["baseline"] = "The reference solution assumes an open boundary."
                plan = research.submit(ledger, request["request"], {
                    **draft, "candidate_id": "H1", "source_ids": ["S1"], "paper_sections": ["A", "B", "C", "D"],
                }, "fixture")["event"]
                statements = [{"field": field, "text": value, "verdict": "design", "reason": "Proposed"}
                              for field, value in draft.items()]
                baseline = next(row for row in statements if row["field"] == "baseline")
                baseline.update(verdict="contradicted", reason="The boundary is closed.", citations=[
                    {"event": source["event"], "page": 1, "quote": text},
                ])
                checked = research.check_content(ledger, plan, {
                    "variables": {}, "facts": [], "bindings": [], "statements": statements,
                })["event"]
            path.unlink()
            restored = self.reopen(folder)
            self.assertEqual(restored["next"]["code"], "source_check_held")
            self.assertTrue(restored["next"]["human_review"])
            self.assertEqual(restored["trace"]["root"], checked)
            stages = restored["discovery"]["stages"]
            self.assertEqual(stages["critique"]["event"], critique)
            self.assertIn("statement_contradicted", {f["code"] for f in stages["plan"]["source_check"]["findings"]})
            nodes = {row["digest"]: row for row in restored["trace"]["events"]}
            self.assertEqual(Path(nodes[source["original"]]["artifact_paths"]["attachment"]).read_text(), text)
            self.assertIn(text, [pointer["value"] for pointer in nodes[checked]["resolved_pointers"]])

    def test_failed_worker_traces_stderr_and_frozen_inputs_without_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = {name: Path(folder) / f"{name}.txt" for name in ("worker", "train", "evaluation")}
            paths["train"].write_bytes(b"training")
            paths["evaluation"].write_bytes(b"evaluation")
            with closing(Ledger(folder, create=True)) as ledger:
                initial = research.init(ledger, "Reproducible failure", "engineering", "Offline", "")["digest"]
                record(ledger, {"kind": "protocol", "actor": "fixture", "question": "Check the worker",
                                "design": "Synthetic", "unit_of_analysis": "row", "data_sources": ["fixture"],
                                "decision_criteria": ["fixed"], "freeze_points": ["before worker"],
                                "parent": initial, "reason": "Freeze the test split",
                                "local_test": {"train_sha256": digest(b"training"),
                                               "evaluation_sha256": digest(b"evaluation"), "cases": {"holdout": 1},
                                               "primary": "holdout", "coverage": [1, 1],
                                               "min_improvement": [1, 100], "timeout_seconds": 10}})
                paths["worker"].write_text("raise ValueError('fixture failure')", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Local fit failed"):
                    execute(ledger, paths=paths)
                failure = ledger.events()[-1]["digest"]
            for path in paths.values():
                path.unlink()
            restored = self.reopen(folder)
            self.assertEqual(restored["next"]["code"], "run_failed")
            self.assertEqual(restored["trace"]["root"], failure)
            self.assertIn("fixture failure", restored["trace"]["stderr_preview"])
            self.assertEqual(restored["journal_head"], failure)
            self.assertEqual(restored["discovery"]["brief"]["event"], initial)
            records = restored["trace"]["events"]
            log = json.loads(Path(records[-1]["artifact_paths"]["attachment"]).read_bytes())
            self.assertIn(b"fixture failure", bytes.fromhex(log["stderr"]))
            self.assertIn("local-test-train", {row["record"].get("local_test_role") for row in records})
