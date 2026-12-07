import copy
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

from asrh.workflows.agents import verify_sources
from asrh.workflows.benchmark import run_benchmark, _fixture
from asrh.workflows.campaign import Campaign, load_config
from asrh.workflows.cli import research_package, snapshot
from asrh.workflows.lab import LabFailed, child_environment, execute
from asrh.workflows.ledger import IntegrityError, Ledger
from asrh.workflows.literature import resolve, search
from asrh.workflows.science import analyze, validate_claim

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "configs" / "robotics.toml"


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "campaign"
        self.ledger = Ledger(self.path, create=True)
        self.addCleanup(self.ledger.close)
        self.campaign = Campaign(self.ledger)
        self.config = load_config(CONFIG)

    def test_end_to_end_resume_and_export(self):
        self.campaign.initialize(self.config)
        self.assertEqual(self.campaign.run(limit=7), "PROTOCOL_FROZEN")
        self.ledger.append("control", "pause", {"paused": True})
        self.assertEqual(self.campaign.run(), "PROTOCOL_FROZEN")
        reader = Ledger(self.path)
        try:
            campaign = Campaign(reader)
            self.assertEqual(campaign.run(unpause=True), "HUMAN_APPROVAL")
            audit = campaign.audit()
            self.assertGreater(audit["artifact_references"], 20)
            self.assertEqual(audit["analysis"]["trajectories"], 24)
            self.assertEqual(campaign.gate("G4"), "PASS")
            self.assertTrue(campaign.value("INDEPENDENT_REPRODUCTION", "reproduction")["matched"])
            self.assertIn("INDEPENDENT_REPRODUCTION", snapshot(campaign)["stages"])
            with self.assertRaisesRegex(IntegrityError, "passing gates"):
                campaign.approve("Human", True)
            with self.assertRaises(IntegrityError):
                campaign.commit("COMPLETE", {})
            output = Path(self.temp.name) / "run.zip"
            research_package(campaign, output)
            with ZipFile(output) as package:
                tex = package.read("manuscript.tex").decode()
                self.assertIn("\\documentclass", tex)
                self.assertIn(f"{audit['analysis']['effect_m']:.4f}", tex)
                self.assertNotIn(".env", package.namelist())
                self.assertNotIn("ASRH_TEST_FAKE_CREDENTIAL", "".join(package.namelist()))
                for filename in package.namelist():
                    self.assertNotIn(b"placeholder-secret-value", package.read(filename))
                self.assertIn("confirmatory.json", package.namelist())
                self.assertIn("reviewers.json", package.namelist())
            self.assertEqual(len(reader.events("job_start")), 6)
            self.assertEqual(len(reader.events("job_end")), 6)
        finally:
            reader.close()

    def test_budgets_and_failed_job_preservation(self):
        config = copy.deepcopy(self.config)
        config["budget"]["max_jobs"] = 1
        self.campaign.initialize(config)
        self.assertEqual(self.campaign.run(), "BUDGET_EXHAUSTED")
        self.assertEqual(len(self.ledger.events("job_start")), 1)
        with self.assertRaises(LabFailed):
            execute(self.ledger, "intentional_failure", {"job": "checks"},
                    self.ledger.put(b'raise RuntimeError("failure fixture")'),
                    self.config["budget"])
        record = self.ledger.latest("job_end")
        self.assertEqual(record["status"], "failed")
        self.assertIn(b"failure fixture", self.ledger.get(record["artifacts"]["stderr"]))

    def test_frozen_protocol_and_ledger_tampering(self):
        self.campaign.initialize(self.config)
        self.campaign.run(limit=7)
        changed = copy.deepcopy(self.config)
        changed["study"]["development_seed"] += 1
        with self.assertRaises(IntegrityError):
            self.campaign.initialize(changed)
        with self.assertRaises(sqlite3.IntegrityError):
            self.ledger.db.execute("UPDATE journal SET payload='{}' WHERE name='PROTOCOL_FROZEN'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.ledger.db.execute("DELETE FROM journal WHERE kind='stage'")
        key = self.campaign.ref("PROTOCOL_FROZEN", "protocol")
        artifact = self.path / "objects" / key[:2] / key
        artifact.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(IntegrityError, "Hash mismatch"):
            self.campaign.audit()
        artifact.unlink()
        with self.assertRaisesRegex(IntegrityError, "Missing artifact"):
            self.campaign.audit()

    def test_gate_bypass_and_sealed_development_denied(self):
        self.campaign.initialize(self.config)
        with self.assertRaises(IntegrityError):
            self.campaign.commit("HUMAN_APPROVAL", {})
        self.assertIsNone(self.ledger.latest("sealed"))
        self.campaign.run(limit=11)
        candidate = self.campaign.value("CANDIDATE_FROZEN", "candidate")
        with self.assertRaisesRegex(IntegrityError, "evaluator"):
            execute(self.ledger, "unauthorized", {"job": "final", "seed": 1,
                    "count": 8, **candidate}, self.campaign.ref("INITIALIZED", "source"),
                    self.config["budget"])
        self.assertIsNone(self.ledger.latest("sealed"))
        self.assertNotIn("unauthorized", [row["name"] for row in self.ledger.events("job_start")])

    def test_negative_result_and_fabricated_metrics(self):
        config = copy.deepcopy(self.config)
        config["study"]["minimum_improvement_m"] = .99
        self.campaign.initialize(config)
        self.assertEqual(self.campaign.run(), "HUMAN_APPROVAL")
        claim = self.campaign.value("EVIDENCE_VERIFICATION", "claim")
        self.assertEqual(claim["outcome"], "negative")
        analysis = self.campaign.audit()["analysis"]
        with self.assertRaises(IntegrityError):
            validate_claim({**claim, "status": "supported", "effect_m": 99}, analysis,
                           claim["analysis_hash"], claim["experiment_hash"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.ledger.db.execute("UPDATE journal SET payload='{}' WHERE name='INDEPENDENT_PEER_REVIEW'")

    def test_credentials_and_publication_config(self):
        with mock.patch.dict(os.environ, {"ASRH_TEST_FAKE_CREDENTIAL": "placeholder-secret-value"}):
            self.assertNotIn("ASRH_TEST_FAKE_CREDENTIAL", child_environment())
        config = copy.deepcopy(self.config)
        config["publication"]["auto_submit"] = True
        path = Path(self.temp.name) / "unsafe.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "auto-submission"):
            load_config(path)
        result = subprocess.run([sys.executable, "-m", "asrh", "submit"], cwd=ROOT,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)

    def test_invalid_citations_and_known_answer_benchmarks(self):
        with self.assertRaises(IntegrityError):
            verify_sources([{"doi": "10.0000/fabricated"}])
        report = run_benchmark()
        self.assertEqual(report["failed"], 0, report)
        self.assertGreaterEqual(report["passed"], 10)

    def test_distinct_decision_regions(self):
        result, validation = _fixture()
        base = {"bootstrap_seed": 1, "minimum_improvement_m": .01}
        self.assertEqual(analyze(result, validation, base)["outcome"], "supported")
        self.assertEqual(analyze(result, validation, {**base, "minimum_improvement_m": .04})["outcome"],
                         "negative")

    def test_crossref_metadata_is_unverified_source_support(self):
        item = {"DOI": "10.3390/ma16020683", "title": ["Identification fixture"], "type": "journal-article"}
        with mock.patch("asrh.workflows.literature._get", return_value={"items": [item, item]}):
            result = search("differential drive", 2)
            self.assertEqual(len(result["records"]), 1)
            self.assertEqual(result["records"][0]["source_level_support"], "unverified")
        with mock.patch("asrh.workflows.literature._get", return_value=item):
            self.assertEqual(resolve(item["DOI"])["doi"], item["DOI"])
            with self.assertRaises(ValueError):
                resolve("10.1234/mismatched")

if __name__ == "__main__":
    unittest.main()
