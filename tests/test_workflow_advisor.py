from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asrh.workflows import advisor, research
from asrh.workflows.campaign import load_config
from asrh.workflows.ledger import Ledger, encode
from asrh.workflows.study import trace


ROOT = Path(__file__).resolve().parents[1]


class LocalAdvisor(unittest.TestCase):
    def test_find_archived_passage_and_reuse_as_bounded_role_input(self):
        with tempfile.TemporaryDirectory() as folder, closing(Ledger(folder, create=True)) as ledger:
            research.init(ledger, "Độ hội tụ của bộ giải", "simulation", "Local CPU", "")
            path = Path(folder) / "paper.txt"
            path.write_text("Front matter\fThe solver convergence improved on the refined mesh.", encoding="utf-8")
            full = research.add_full_text(ledger, path, "Local fixture", "Version one")
            with patch("asrh.workflows.research.search_snapshot", side_effect=AssertionError("unexpected network")):
                guide = advisor.guide(ledger, "resources", query="solver convergence")
            row, = guide["local_search"]["records"]
            self.assertEqual(row["local_event"], full["event"])
            self.assertEqual(row["page"], 2)
            request = research.prepare(ledger, "ideate", searches=[guide["local_search"]["digest"]])
            source, = request["context"]["sources"]
            self.assertEqual(source["support"], "archived_excerpt")
            self.assertNotIn("Front matter", source["note"])
            chain = trace(ledger, request["request"])["events"]
            self.assertIn(full["original"], {node["digest"] for node in chain})
            self.assertIn("regression-mae", advisor.guide(ledger, "test")["experiment_methods"])

    def test_simulation_requires_ready_preflight_and_traces_virtual_handoff(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config_path = ROOT / "configs" / "robotics.toml"
            with closing(Ledger(root / "research", create=True)) as ledger:
                research.init(ledger, "Analytical feasibility", "engineering", "Virtual smoke check", "")
                blocked_config = root / "blocked.json"
                config = load_config(config_path)
                config["execution"]["sandbox_required"] = True
                blocked_config.write_bytes(encode(config))
                blocked = advisor.guide(ledger, "simulate", config=blocked_config)
                self.assertEqual(blocked["simulation"]["status"], "blocked")
                target = root / "virtual"
                with self.assertRaisesRegex(ValueError, "successful simulation preflight"):
                    advisor.simulate(ledger, blocked["event"], target, 6)
                self.assertFalse(target.exists())
                ready = advisor.guide(ledger, "simulate", config=config_path)
                self.assertEqual(ready["simulation"]["adapter"], "analytical")
                self.assertEqual(ready["simulation"]["status"], "runtime_ready")
                launched = advisor.simulate(ledger, ready["event"], target, 6)
                self.assertTrue(launched["virtual"])
                self.assertIn(launched["state"], ("FEASIBILITY_TEST", "PROTOCOL_DESIGN"))
                with closing(Ledger(target)) as virtual:
                    self.assertEqual(virtual.audit()["journal_head"], launched["journal_head"])
                chain = trace(ledger, launched["event"])["events"]
                self.assertIn(ready["event"], {node["digest"] for node in chain})
