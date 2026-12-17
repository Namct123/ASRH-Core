import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from asrh.v2.store import Project
from asrh.v2.protocol import preflight

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/v2/oscillator.json"


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.p = json.loads(EXAMPLE.read_bytes())

    def project(self, name="demo", cls=Project, create=True):
        s = cls(self.root, name, create)
        self.addCleanup(s.close)
        return s


class Foundation(Fixture):
    def test_qualification(self):
        self.p["metrics"] = {"warp_stiffness": "N/m"}
        self.p["cases"] = [dict(seed=i, c=1, stage="qualification", measurements={}) for i in range(27)]
        self.p["cases"].append(dict(seed=27, c=1, stage="HOLD", measurements=self.p["metrics"]))
        s = self.project()
        r = s.register(self.p)
        self.assertEqual(r["status"], "PROTOCOL_UNSATISFIABLE")
        self.assertEqual(sum("missing measurement" in x for x in r["errors"]), 28)
        self.assertEqual(s.stage, "HOLD")
        with self.assertRaises(ValueError):
            s.move("PROTOCOL_LOCKED")
        self.assertFalse(s.sql("SELECT * FROM jobs").fetchall())

    def test_namespace_and_migration(self):
        with self.assertRaises(ValueError):
            self.project("../bad")
        a = self.project()
        a.register(self.p)
        b = self.project("other")
        b.register(self.p)
        a.move("PROTOCOL_LOCKED")
        a.move("PAUSED")
        self.assertEqual(self.project(create=False).stage, "PAUSED")
        a.move("PROTOCOL_LOCKED")
        self.assertEqual(b.stage, "PREFLIGHT")
        with self.assertRaises(ValueError):
            a.move("SEALED_EVALUATION")
        b.sql("PRAGMA user_version=99")
        with self.assertRaises(ValueError):
            self.project("other", create=False)

    def test_missing_dependency(self):
        self.p["dependencies"].append("absent_library")
        self.assertIn("dependency/hardware/path", preflight(self.p)["preflight_report.json"]["errors"])

    def test_token_cap(self):
        self.p["budget"]["tokens"] = 1
        self.assertIn("budget",preflight(self.p)["preflight_report.json"]["errors"])
