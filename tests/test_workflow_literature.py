import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from asrh.workflows.cli import main
from asrh.workflows.ledger import Ledger


class LiteratureSearch(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name) / "library"

    def cli(self, *args, code=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = main(["--workspace", str(self.workspace), *args])
        self.assertEqual(result, code, stderr.getvalue())
        return json.loads(stdout.getvalue()) if stdout.getvalue() else stderr.getvalue()

    @mock.patch("asrh.workflows.literature.urlopen")
    def test_combined_search_and_offline_audit(self, urlopen):
        crossref = {"message": {"total-results": 3, "items": [
            {"DOI": "10.1234/Example", "title": ["Crossref title"]},
        ]}}
        openalex = {"meta": {"count": 9}, "results": [
            {"id": "https://openalex.org/W2", "display_name": "No DOI"},
            {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1234/EXAMPLE",
             "display_name": "OpenAlex title", "referenced_works": ["https://openalex.org/W3"]},
        ]}

        def respond(request, *, timeout):
            url = urlsplit(request.full_url)
            params = parse_qs(url.query)
            self.assertNotIn("api_key", params)
            if url.hostname == "api.crossref.org":
                self.assertIsNone(request.get_header("Authorization"))
                return io.BytesIO(json.dumps(crossref).encode())
            self.assertEqual(url.hostname, "api.openalex.org")
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-secret")
            self.assertEqual(params["filter"], ["publication_year:2025"])
            self.assertEqual(params["page"], ["2"])
            return io.BytesIO(json.dumps(openalex).encode())

        urlopen.side_effect = respond
        with mock.patch.dict("os.environ", {"OPENALEX_API_KEY": "fixture-secret"}):
            output = self.cli("literature", "search", "urban heat", "--provider", "both",
                              "--openalex-filter", "publication_year:2025", "--page", "2", "--limit", "2")
        self.assertEqual(output["status"], "complete")
        first, second = output["records"]
        self.assertEqual(first["sources"], ["Crossref", "OpenAlex"])
        self.assertEqual(first["referenced_works"], ["https://openalex.org/W3"])
        self.assertEqual(first["source_level_support"], "unverified")
        self.assertIsNone(second["doi"])
        self.assertTrue(output["providers"][1]["pagination"]["more_reported"])

        urlopen.reset_mock(side_effect=True)
        urlopen.side_effect = AssertionError("Offline commands cannot use the network")
        digest = output["digest"]
        self.assertEqual(self.cli("literature", "list")[0]["digest"], digest)
        saved = self.cli("literature", "show", digest)
        self.assertEqual(saved["providers"][0]["response"], crossref["message"])
        self.assertEqual(saved["providers"][1]["response"], openalex)
        self.assertNotIn("fixture-secret", json.dumps(saved))
        self.assertEqual(self.cli("evidence", "audit")["artifact_references"], 1)
        urlopen.assert_not_called()

        ledger = Ledger(self.workspace)
        try:
            artifact = ledger.events("literature_search")[0]["payload"]["artifacts"]["snapshot"]
        finally:
            ledger.close()
        (self.workspace / "objects" / artifact[:2] / artifact).write_bytes(b"tampered")
        self.assertIn("Hash mismatch", self.cli("evidence", "audit", code=1))

    @mock.patch("asrh.workflows.literature.urlopen")
    def test_failed_provider_is_saved_without_losing_crossref_results(self, urlopen):
        item = {"DOI": "10.1234/example", "title": ["Example"]}
        crossref = json.dumps({"message": {"total-results": 1, "items": [item]}}).encode()
        error = HTTPError("https://api.openalex.org/works", 429, "rate limit", None, None)
        urlopen.side_effect = [io.BytesIO(crossref), io.BytesIO(crossref), error]

        default = self.cli("literature", "search", "example")
        self.assertEqual(default["search_provider"], "Crossref REST")
        partial = self.cli("literature", "search", "example", "--provider", "both", code=1)
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["records"], default["records"])
        saved = self.cli("literature", "show", partial["digest"])
        self.assertEqual(saved["providers"][1]["http_status"], 429)
        self.assertEqual(self.cli("evidence", "audit")["artifact_references"], 2)
