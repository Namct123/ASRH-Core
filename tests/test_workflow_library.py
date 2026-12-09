from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asrh.workflows import library, research
from asrh.workflows.ledger import Ledger
from asrh.workflows.study import trace


ROOT = Path(__file__).resolve().parents[1]


class LocalLibrary(unittest.TestCase):
    def cli(self, workspace, *args):
        result = subprocess.run([sys.executable, "-m", "asrh", "--workspace", str(workspace), *args],
                                cwd=ROOT, check=True, capture_output=True, timeout=20)
        return json.loads(result.stdout)

    def test_two_studies_reuse_pinned_source_after_library_is_unavailable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            catalog = root / "library"
            original = root / "fixture.txt"
            excerpt = "Convergence depends on the frozen stopping criterion."
            original.write_text(f"Methods\f{excerpt}", encoding="utf-8")
            self.cli(catalog, "library", "init")
            item = self.cli(catalog, "library", "add", "--kind", "paper", "--title", "Solver review",
                            "--origin", "fixture:solver", "--version", "v1", "--license", "CC BY 4.0",
                            "--actor", "Local reviewer", "--file", str(original))
            original.unlink()
            result = self.cli(catalog, "library", "find", "solver", "--kind", "paper")
            self.assertEqual(result[0]["event"], item["event"])
            self.assertEqual(self.cli(catalog, "library", "show", item["event"], "--page", "2")["pages"][0]["text"],
                             excerpt)

            targets = []
            for name in ("simulation", "ai"):
                target = root / name
                self.cli(target, "research", "init", f"Test {name}", "--domain", name, "--constraints", "Offline")
                copied = self.cli(catalog, "library", "use", item["event"], "--target", str(target))
                self.assertEqual(copied, self.cli(catalog, "library", "use", item["event"], "--target", str(target)))
                targets.append((target, copied))
            catalog.rename(root / "library-moved")

            self.assertNotEqual(targets[0][1]["event"], targets[1][1]["event"])
            for target, copied in targets:
                restored = self.cli(target, "research", "show-full-text", copied["event"], "--page", "2")
                self.assertEqual(restored["pages"][0]["text"], excerpt)
                self.assertEqual(restored["original_sha256"], item["file_sha256"])
                with closing(Ledger(target)) as ledger:
                    search = research.collect_local(ledger, query="stopping criterion", include_full_text=True)
                    prepared = research.prepare(ledger, "ideate", searches=[search["digest"]])
                    chain = trace(ledger, prepared["request"])["events"]
                    event = next(row for row in chain if row["digest"] == copied["event"])
                    self.assertEqual(event["record"]["library_resource"]["imported_by"], "Local reviewer")
                    self.assertEqual(event["record"]["library_resource"]["version"], "v1")
                    self.assertEqual(event["record"]["library_resource"]["license"], "CC BY 4.0")
                    self.assertEqual(event["payload"]["artifacts"]["attachment"], copied["library_extract_sha256"])
                    self.assertEqual(event["record"]["library_item"], item["event"])

    def test_catalog_keeps_file_versions_and_accepts_metadata_only_tools(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with closing(Ledger(root / "catalog", create=True)) as ledger:
                library.init(ledger)
                file = root / "numbers.csv"
                file.write_bytes(b"value\n42\n")
                args = dict(kind="dataset", title="Reading counts", origin="fixture:data", version="v1",
                            license="Internal use", actor="Importer", path=file)
                original = library.add(ledger, **args)
                self.assertEqual(library.add(ledger, **args), original)
                file.write_bytes(b"value\n43\n")
                with self.assertRaisesRegex(ValueError, "version already exists"):
                    library.add(ledger, **args)
                successor = library.add(ledger, **{**args, "version": "v2"})
                self.assertNotEqual(successor["file_sha256"], original["file_sha256"])
                self.assertEqual(library.show(ledger, original["event"])["version"], "v1")
                tool = library.add(ledger, kind="tool", title="Synthetic solver", origin="fixture:tool",
                                   version="v1", license="Internal use", actor="Importer")
                self.assertIsNone(tool["file_sha256"])
                self.assertEqual([row["event"] for row in library.find(ledger, "solver", kind="tool")], [tool["event"]])
                with closing(Ledger(root / "study", create=True)) as study:
                    research.init(study, "Use catalog materials", "general", "Offline", "")
                    copied_data = library.use(ledger, study, successor["event"])
                    self.assertEqual(copied_data["category"], "dataset")
                    self.assertEqual(study.get(successor["file_sha256"]), b"value\n43\n")
                    copied_tool = library.use(ledger, study, tool["event"])
                    request = research.prepare(study, "ideate", materials=[copied_tool["event"]])
                    self.assertEqual(request["context"]["sources"][0]["support"], "metadata_only")
