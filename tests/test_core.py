import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from asrh.agent_evaluation import benchmark, review
from asrh.agents import AgentInput, OfflineProvider
from asrh.authenticated import parse_events
from asrh.benchmark_fixture import CLAIMS
from asrh.campaign import freeze, open_ledger, run, status
from asrh.lab import BudgetExhausted, LabFailed
from asrh.ledger import IntegrityError


EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class CampaignTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.campaign = self.root / "campaign"
        self.source = self.root / "worker.py"
        copyfile(EXAMPLES / "worker.py", self.source)

    def freeze(self):
        return freeze(self.campaign, EXAMPLES / "protocol.json", self.source, EXAMPLES / "input.json")

    def test_frozen_source_budget_and_reproduction(self):
        artifacts = self.freeze()
        with self.assertRaises(IntegrityError):
            self.freeze()
        self.source.write_text("raise AssertionError()", encoding="utf-8")
        result = run(self.campaign)
        self.assertEqual(result["result"]["paired_improvements"], [-1, 2, 3])
        with self.assertRaises(BudgetExhausted):
            run(self.campaign)
        report = status(self.campaign)
        self.assertEqual(report["frozen_artifacts"], artifacts)
        self.assertEqual(report["attempts"][0]["payload"]["artifacts"]["result"], result["result_sha256"])
        fresh = self.root / "reproduction"
        freeze(fresh, EXAMPLES / "protocol.json", EXAMPLES / "worker.py", EXAMPLES / "input.json")
        self.assertEqual(run(fresh), result)

    def test_tampered_artifact_blocks_execution(self):
        key = self.freeze()["source"]
        (self.campaign / "objects" / key[:2] / key).write_bytes(b"tampered")
        with self.assertRaises(IntegrityError):
            run(self.campaign)
        with open_ledger(self.campaign) as ledger:
            self.assertEqual(ledger.events("job_start"), [])

    def test_failed_worker_preserves_evidence(self):
        self.source.write_text("raise RuntimeError('demonstration failure')", encoding="utf-8")
        self.freeze()
        with self.assertRaises(LabFailed):
            run(self.campaign)
        attempt = status(self.campaign)["attempts"][0]["payload"]
        self.assertEqual(attempt["status"], "failed")
        self.assertIn("stderr", attempt["artifacts"])

    def test_confirmatory_stage_rejected(self):
        spec = json.loads((EXAMPLES / "protocol.json").read_bytes())
        spec["stage"] = "confirmatory"
        protocol = self.root / "sealed.json"
        protocol.write_text(json.dumps(spec), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "only development"):
            freeze(self.campaign, protocol, self.source, EXAMPLES / "input.json")
        self.assertFalse(self.campaign.exists())


class AgentTests(unittest.TestCase):
    def test_offline_provider(self):
        expected = {"stage": "design"}
        provider = OfflineProvider({"generation": lambda request: {"stage": request.stage}})
        self.assertEqual(provider.respond(AgentInput("generation", "design", {})), expected)

    def test_tool_activity_invalidates_agent_session(self):
        stream = json.dumps({"type": "item.completed", "item": {"type": "command_execution"}})
        receipt, _ = parse_events(stream)
        self.assertEqual(receipt["failure"], "tool_activity_disqualifies_session")

    def test_matched_budget_benchmark(self):
        def mock_session(prompt, schema, output, **settings):
            packet = json.loads(prompt.split("\nCurrent task:\n")[-1])
            return {"verdicts": [
                {"claim_id": claim, "verdict": CLAIMS[claim][2],
                 "evidence_ids": [CLAIMS[claim][0]], "reason": "synthetic test"}
                for claim in packet["claims"]
            ]}, {"usage": {}}

        with TemporaryDirectory() as tmp, patch("asrh.agent_evaluation.run_session", mock_session):
            result = benchmark(Path(tmp) / "benchmark", model="test-model")
        self.assertEqual(len(result["comparison"]), 3)
        for mode in result["comparison"].values():
            self.assertEqual(mode["attempted_sessions"], 2)
            self.assertEqual(mode["both_correct"], 12)

    def test_review_uses_approved_packet_for_four_roles(self):
        with TemporaryDirectory() as tmp:
            packet = Path(tmp) / "packet.json"
            packet.write_text('{"E1": "Synthetic evidence"}', encoding="utf-8")
            response = ({"findings": [{"evidence_ids": ["E1"]}]}, {"usage": {}})
            with patch("asrh.agent_evaluation.run_session", return_value=response) as session:
                result = review(packet, Path(tmp) / "review", model="test-model")
            self.assertEqual(session.call_count, 4)
            self.assertTrue(all(row["valid_evidence_ids"] for row in result.values()))
