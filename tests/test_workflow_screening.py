import io
import json
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from asrh.workflows.cli import main
from asrh.workflows.ledger import Ledger
from asrh.workflows.screening import screen
from asrh.workflows.study import record, trace


class Screening(unittest.TestCase):
    def test_role_projection_and_explicit_human_gate(self):
        with tempfile.TemporaryDirectory() as directory, closing(Ledger(directory, create=True)) as ledger:
            protocol = record(ledger, {
                "kind": "protocol", "actor": "Fixture",
                "question": "Which reports measure temperatures?", "design": "Screening test",
                "unit_of_analysis": "Report", "data_sources": ["Archived metadata"],
                "decision_criteria": ["Outdoor evidence"], "freeze_points": ["Before lookup"],
                "query": "outdoor air", "limit_per_provider": 2, "private_notes": "private protocol canary",
                "screening": {"include_groups": [["air temperature"]], "exclude_terms": ["simulation only"]},
                "workflow": [
                    {"id": "proposal", "requires": "evidence", "expect": {"/status": "complete"}},
                    {"id": "human", "requires": "evidence", "authority": "human"},
                ],
            })["digest"]
            snapshot = ledger.object({"query": "outdoor air", "limit": 2, "records": [
                {"title": "Urban air temperature", "doi": "10.1234/example", "pdf": "private source canary"},
                {"title": "Simulation only", "abstract": "private abstract canary"},
            ]})
            search = ledger.append("literature_search", "crossref", {
                "status": "complete", "artifacts": {"snapshot": snapshot},
            })
            with mock.patch.dict("os.environ", {"OPENALEX_API_KEY": "private environment canary"}), mock.patch(
                "asrh.workflows.screening.subprocess.run", wraps=subprocess.run
            ) as worker:
                proposal = screen(ledger, search)
            call = worker.call_args.kwargs
            self.assertNotIn("OPENALEX_API_KEY", call["env"])
            self.assertNotIn(str(ledger.root), str(call["cwd"]))
            self.assertNotIn(b"canary", call["input"])
            self.assertEqual(json.loads(call["input"])["candidates"], [
                {"id": "1", "title": "Urban air temperature"}, {"id": "2", "title": "Simulation only"},
            ])
            graph = trace(ledger, proposal["proposal"])
            self.assertEqual(Path(graph["events"][-2]["artifact_paths"]["attachment"]).read_bytes(), call["input"])
            self.assertEqual([item["suggestion"] for item in proposal["suggestions"]],
                             ["retrieve_full_text", "likely_exclude"])

            document = {
                "kind": "checkpoint", "actor": "Fixture", "protocol": protocol,
                "outcome": "pass", "description": "Checked role response",
                "links": [{"event": proposal["proposal"], "artifact": "attachment", "locator": "Result"}],
            }
            record(ledger, {**document, "gate": "proposal"})
            with self.assertRaisesRegex(ValueError, "human screening approval command"):
                record(ledger, {**document, "gate": "human", "attested": True})
            review = Path(directory) / "review.json"
            decisions = [{"id": "1", "decision": "retrieve_full_text", "reason": "Check primary source"},
                         {"id": "2", "decision": "uncertain", "reason": "I would check the abstract"}]
            args = ["--workspace", directory, "study", "approve-screening", proposal["proposal"], str(review),
                    "--protocol", protocol, "--gate", "human", "--signer", "Synthetic Reviewer",
                    "--reason", "Test-only review", "--outcome", "pass"]
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args)
            review.write_text(json.dumps({"decisions": decisions[:1]}), encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(main([*args, "--attest"]), 1)
            self.assertIn("every candidate exactly once", stderr.getvalue())
            self.assertEqual(len(ledger.audit()["study_records"]["workflow"]["passed"]), 1)

            review.write_text(json.dumps({"decisions": decisions}), encoding="utf-8")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main([*args, "--attest"]), 0)
            approval = json.loads(stdout.getvalue())
            self.assertEqual(approval["authority"], "human")
            chain = trace(ledger, approval["digest"])["events"]
            self.assertEqual(chain[-1]["record"]["review"]["decisions"], decisions)
            self.assertEqual([item["gate"] for item in ledger.audit()["study_records"]["workflow"]["passed"]],
                             ["proposal", "human"])
