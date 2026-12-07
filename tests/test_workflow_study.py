import io
import json
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from asrh.workflows.cli import main
from asrh.workflows.ledger import Ledger
from asrh.workflows.study import record


class StudyRecords(unittest.TestCase):
    def test_workflow_rejects_bypass_and_retains_failed_attempts(self):
        with tempfile.TemporaryDirectory() as directory, closing(Ledger(directory, create=True)) as ledger:
            protocol = record(ledger, {
                "kind": "protocol", "actor": "Reviewer", "question": "Is the export complete?",
                "design": "Observational audit", "unit_of_analysis": "Record",
                "data_sources": ["public CSV"], "decision_criteria": ["Schema and trace checks"],
                "freeze_points": ["Before data collection"],
                "workflow": [
                    {"id": "data_lock", "requires": "evidence", "expect": {"/verified": True}},
                    {"id": "review", "requires": "claim"},
                ],
            })["digest"]
            common = {"actor": "Reviewer", "protocol": protocol, "description": "Checked"}
            first = record(ledger, {**common, "kind": "evidence", "source": "fixture", "locator": "root"},
                           attachment=b'{"verified":1}')["digest"]
            link = {"event": first, "artifact": "attachment", "locator": "verification flag"}
            checkpoint = {**common, "kind": "checkpoint", "gate": "data_lock", "outcome": "pass", "links": [link]}
            with self.assertRaisesRegex(ValueError, "next workflow gate"):
                record(ledger, {**checkpoint, "gate": "review"})
            with self.assertRaisesRegex(ValueError, "disagrees with frozen expectations"):
                record(ledger, checkpoint)
            record(ledger, {**checkpoint, "outcome": "fail"})
            state = ledger.audit()["study_records"]["workflow"]
            self.assertEqual(state["failed_attempts"], 1)
            self.assertFalse(state["passed"])
            verified = record(ledger, {**common, "kind": "evidence", "source": "fixture", "locator": "root"},
                              attachment=b'{"verified":true}')["digest"]
            link = {**link, "event": verified}
            passed = record(ledger, {**checkpoint, "links": [link]})["digest"]
            review = {**checkpoint, "gate": "review", "links": [link]}
            with self.assertRaisesRegex(ValueError, "support must match"):
                record(ledger, review)
            claim = record(ledger, {**common, "kind": "claim", "timing": "preplanned", "links": [link]})["digest"]
            review["links"] = [{"event": claim, "artifact": "record", "locator": "description"}]
            final = record(ledger, review)
            self.assertEqual(final["previous_gate"], passed)
            state = ledger.audit()["study_records"]["workflow"]
            self.assertEqual([item["gate"] for item in state["passed"]], ["data_lock", "review"])
            self.assertEqual(state["failed_attempts"], 1)
            with self.assertRaisesRegex(ValueError, "next workflow gate"):
                record(ledger, review)

    def test_frozen_protocol_and_offline_evidence_trace(self):
        with tempfile.TemporaryDirectory() as directory, closing(Ledger(directory, create=True)) as ledger:
            protocol = {
                "kind": "protocol", "actor": "Test reviewer", "question": "What was measured?",
                "design": "Systematic review pilot", "unit_of_analysis": "Report",
                "data_sources": ["Crossref"], "decision_criteria": ["Primary reports"],
                "freeze_points": ["Before searching"],
            }
            first = record(ledger, protocol)
            source = ledger.object({"records": [{"doi": "10.1234/example"}]})
            search = ledger.append("literature_search", "crossref", {
                "status": "complete", "artifacts": {"snapshot": source},
            })
            evidence = {
                "kind": "evidence", "protocol": first["digest"], "actor": "Test reviewer",
                "description": "Extracted from Methods", "locator": "Methods, paragraph 1",
                "source": "https://doi.org/10.1234/example",
                "links": [{"event": search, "artifact": "snapshot", "locator": "First search result",
                           "pointer": "/records/0/doi"}],
            }
            with self.assertRaisesRegex(ValueError, "does not resolve"):
                record(ledger, {**evidence, "links": [{**evidence["links"][0], "pointer": "/missing"}]})
            extracted = record(ledger, evidence, attachment=b"Air temperature was measured.")
            claim = {
                "kind": "claim", "protocol": first["digest"], "actor": "Test reviewer",
                "description": "The report measures air temperature.", "timing": "preplanned",
                "links": [{"event": extracted["digest"], "artifact": "attachment", "locator": "Line 1"}],
            }
            conclusion = record(ledger, claim)
            with self.assertRaisesRegex(ValueError, "current protocol digest"):
                record(ledger, protocol)
            second = record(ledger, {**protocol, "parent": first["digest"], "reason": "Clarify eligibility"})
            self.assertEqual(second["version"], 2)
            self.assertTrue(second["after_observations"])
            with self.assertRaisesRegex(ValueError, "same frozen protocol"):
                record(ledger, {**claim, "protocol": second["digest"]})
            with self.assertRaisesRegex(ValueError, "Claims link to evidence"):
                record(ledger, {**claim, "links": evidence["links"]})

            output = io.StringIO()
            with mock.patch("asrh.workflows.literature.urlopen", side_effect=AssertionError("offline")), redirect_stdout(output):
                self.assertEqual(main(["--workspace", directory, "study", "trace", conclusion["digest"]]), 0)
            chain = json.loads(output.getvalue())["events"]
            self.assertEqual([event["name"] for event in chain], ["protocol", "crossref", "evidence", "claim"])
            self.assertEqual(chain[2]["resolved_pointers"][0]["value"], "10.1234/example")
            attachment = Path(chain[2]["artifact_paths"]["attachment"])
            self.assertEqual(attachment.read_bytes(), b"Air temperature was measured.")
            self.assertEqual(ledger.audit()["study_records"]["claims"], 1)

            attachment.write_bytes(b"tampered")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(main(["--workspace", directory, "evidence", "audit"]), 1)
            self.assertIn("Hash mismatch", stderr.getvalue())
