import io
import json
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from asrh.workflows.ledger import Ledger
from asrh.workflows.research import (FIELDS, add_full_text, attach, brief, check_content, collect, collect_local, explore,
                           init, prepare, run, run_openai, show_full_text, submit)
from asrh.workflows.study import record, trace


def response_item(stage, candidate):
    return {"id": candidate, "source_ids": ["S1"], **{field: "Test value" for field in FIELDS[stage]}}


class Research(unittest.TestCase):
    def test_content_gate_holds_misattributed_value_and_requires_pass_for_review(self):
        with tempfile.TemporaryDirectory() as directory, closing(Ledger(directory, create=True)) as ledger:
            protocol = init(ledger, "Penguin morphology", "general", "Use archived data", "")["digest"]
            source = Path(directory) / "analysis.json"
            source.write_text('{"r":0.8712017673060114,"minimum_delta":0.02,'
                              '"rationale":"Prespecified minimum after a development pilot."}', encoding="utf-8")
            evidence = attach(ledger, source, "Archived analysis", "Palmer morphology", "source-note")["digest"]
            request = prepare(ledger, "ideate", materials=[evidence])
            proposed = submit(ledger, request["request"], {
                "items": [response_item("ideate", "H1"), response_item("ideate", "H2")],
            }, "fixture")["event"]
            request = prepare(ledger, "critique", previous=proposed)
            assessed = submit(ledger, request["request"], {"items": [
                {**response_item("critique", "H1"), "verdict": "test"},
                {**response_item("critique", "H2"), "verdict": "revise"},
            ]}, "fixture")["event"]
            request = prepare(ledger, "plan", previous=assessed, candidate="H1")
            plan = {"candidate_id": "H1", "source_ids": ["S1"], "paper_sections": ["A", "B", "C", "D"],
                    **{field: "Draft" for field in FIELDS["plan"]},
                    "baseline": "The correlation between bill length and species was 0.871.",
                    "primary_metric": "Correlation between bill length and species",
                    "decision_rule": "Reject if below 0.871."}
            bad = submit(ledger, request["request"], plan, "fixture")["event"]
            with self.assertRaisesRegex(ValueError, "content check is unchecked"):
                brief(ledger, bad, for_review=True)

            spec = {"quantity": "Pearson r", "unit": "dimensionless"}
            observed = {**spec, "id": "observed", "event": evidence, "pointer": "/r", "kind": "observation",
                        "variables": ["flipper", "mass"]}
            manifest = {"variables": {"flipper": ["flipper length"], "mass": ["body mass"],
                                      "bill": ["bill length"], "species": ["species"]}, "facts": [observed],
                        "bindings": [
                            {**spec, "field": "baseline", "literal": "0.871", "use": "observation", "fact": "observed"},
                            {**spec, "field": "decision_rule", "literal": "0.871", "use": "threshold", "fact": "observed"},
                        ]}
            held = check_content(ledger, bad, manifest)
            self.assertEqual(held["status"], "held")
            self.assertTrue(all(check["numeric_match"] for check in held["checks"]))
            self.assertEqual([finding["code"] for finding in held["findings"]],
                             ["variables_mismatch", "variables_mismatch", "observed_value_used_as_threshold"])
            with self.assertRaisesRegex(ValueError, "content check is held"):
                brief(ledger, bad, for_review=True)
            self.assertIn("Content check: held", brief(ledger, bad))
            nodes = trace(ledger, held["event"])["events"]
            self.assertIn(evidence, {node["digest"] for node in nodes})
            fake = {"manifest": manifest, "result": {key: value for key, value in held.items() if key != "event"}}
            fake["result"]["status"] = "pass"
            with self.assertRaisesRegex(ValueError, "does not match the archived plan and sources"):
                record(ledger, nodes[-1]["record"], attachment=json.dumps(fake).encode())

            clean_plan = {
                **plan, "baseline": "Flipper length and body mass correlation was 0,871.",
                "primary_metric": "Flipper length and body mass correlation",
                "decision_rule": "Require .02.",
            }
            revised = submit(ledger, request["request"], clean_plan, "fixture")["event"]
            clean = {**manifest, "facts": [observed, {
                **observed, "id": "delta", "kind": "threshold", "pointer": "/minimum_delta",
                "rationale_pointer": "/rationale",
            }], "bindings": [
                {**manifest["bindings"][0], "literal": "0,871"},
                {**manifest["bindings"][1], "literal": ".02", "fact": "delta"},
            ]}
            bad_unit = {**clean, "bindings": [{**clean["bindings"][0], "unit": "percent"}]}
            incomplete = check_content(ledger, revised, bad_unit)
            self.assertEqual({finding["code"] for finding in incomplete["findings"]},
                             {"unit_mismatch", "unbound_numeric_literal"})
            checked = check_content(ledger, revised, clean)
            self.assertEqual(checked["status"], "pass")
            with self.assertRaisesRegex(ValueError, "requires a full-text statement check"):
                brief(ledger, revised, for_review=True)
            paper = Path(directory) / "paper.txt"
            passage = "Pearson correlation of flipper length and body mass was 0.871."
            paper.write_text(f"Methods\fResults: {passage}", encoding="utf-8")
            archived = add_full_text(ledger, paper, "local fixture", "v1")
            self.assertEqual(show_full_text(ledger, archived["event"], query="BODY MASS")["pages"],
                             [{"page": 2, "text": f"Results: {passage}"}])
            statements = [{"field": field, "text": clean_plan[field], "verdict": "design", "reason": "Proposed"}
                          for field in FIELDS["plan"]]
            baseline = next(item for item in statements if item["field"] == "baseline")
            baseline.update(verdict="supported", reason="Same variables and value", citations=[{
                "event": archived["event"], "page": 1, "quote": passage,
            }])
            clean["statements"] = statements
            self.assertEqual(check_content(ledger, revised, clean)["findings"][0]["code"],
                             "passage_missing_or_ambiguous")
            baseline["citations"][0]["page"] = 2
            missing = check_content(ledger, revised, {**clean, "statements": statements[1:]})
            self.assertEqual(missing["findings"][0]["code"], "statement_coverage_mismatch")
            checked = check_content(ledger, revised, clean)
            self.assertEqual(checked["status"], "pass")
            chain = trace(ledger, checked["event"])["events"]
            self.assertIn(archived["original"], {node["digest"] for node in chain})
            self.assertIn("Content check: pass", brief(ledger, revised, for_review=True))
            self.assertEqual(ledger.audit()["study_records"]["current_protocol"], protocol)
            record(ledger, {"kind": "protocol", "actor": "fixture", "parent": protocol,
                            "reason": "Freeze the experiment", "question": "Penguin morphology",
                            "design": "Observation", "unit_of_analysis": "record", "data_sources": ["fixture"],
                            "decision_criteria": ["fixture"], "freeze_points": ["fixture"]})
            self.assertEqual(show_full_text(ledger, archived["event"], page=2)["pages"][0]["text"],
                             f"Results: {passage}")

    def test_general_topic_local_discovery_and_default_model(self):
        with tempfile.TemporaryDirectory() as directory, closing(Ledger(directory, create=True)) as ledger:
            init(ledger, "Luồng đi trong thư viện", "general", "Use archived evidence", "")
            source = Path(directory) / "thu-vien.md"
            source.write_bytes(b"RAW-CONTENT-CANARY")
            evidence = attach(ledger, source, "catalogue-v1", "Thống kê thư viện theo giờ.", "source-note")["digest"]
            distractor = Path(directory) / "soil.md"
            distractor.write_bytes(b"separate document")
            attach(ledger, distractor, "other archive", "Soil moisture.", "source-note")
            with mock.patch("asrh.workflows.research.search_snapshot", side_effect=AssertionError("requires no network")):
                matches = collect_local(ledger, query="THU VIEN")
            self.assertEqual([hit["local_event"] for hit in matches["records"]], [evidence])
            request = prepare(ledger, "ideate")
            self.assertEqual(request["context"]["domain"], "general")
            self.assertEqual(request["context"]["sources"][0]["note"], "Thống kê thư viện theo giờ.")
            self.assertNotIn("RAW-CONTENT-CANARY", json.dumps(request))

            model = "test-model:latest"
            installed = {"models": [{"model": model, "digest": "a" * 64, "size": 1024}]}
            answer = {"items": [response_item("ideate", "H1"), response_item("ideate", "H2")]}
            reply = {"model": model, "done": True, "done_reason": "stop",
                     "message": {"content": json.dumps(answer)}}
            with mock.patch("asrh.workflows.research.urlopen", side_effect=AssertionError("no OpenAI fallback")), mock.patch(
                "asrh.workflows.ollama._json", side_effect=[installed, reply, installed],
            ) as transport:
                result = run(ledger, request["request"], "test-model")
            self.assertEqual(result["status"], "complete")
            self.assertEqual([call.args[0] for call in transport.call_args_list], ["/api/tags", "/api/chat", "/api/tags"])
            payload = transport.call_args_list[1].args[1]
            self.assertEqual(payload["format"]["properties"]["items"]["type"], "array")
            self.assertNotIn("tools", payload)
            chain = trace(ledger, result["event"])["events"]
            self.assertIn(evidence, {event["digest"] for event in chain})
            saved = ledger.json(chain[-1]["payload"]["artifacts"]["attachment"])
            self.assertEqual(saved["execution"]["model_digest"], "a" * 64)

            cloud_alias = {"models": [{**installed["models"][0], "remote_host": "https://example.com"}]}
            with mock.patch("asrh.workflows.ollama._json", return_value=cloud_alias) as transport:
                rejected = run(ledger, request["request"], "test-model")
            self.assertEqual(rejected["status"], "failed")
            self.assertEqual([call.args[0] for call in transport.call_args_list], ["/api/tags"])
            ledger.audit()

    def test_discovery_to_paper_with_bounded_stage_inputs(self):
        with tempfile.TemporaryDirectory() as directory, closing(Ledger(directory, create=True)) as ledger:
            init(ledger, "Solver tolerance", "simulation", "CPU only", "A competing mechanism")
            snapshots = []
            for purpose in ("one", "two", "three"):
                snapshots.append({"query": purpose, "providers": [{"provider": "crossref", "status": "complete"}],
                                  "records": [{"doi": "10.1234/example", "title": "Known study", "private": "CANARY"}]})
            with mock.patch("asrh.workflows.research.search_snapshot", side_effect=snapshots):
                collection = collect(ledger, provider="crossref", limit=4, datasets=False)
            self.assertEqual(len(collection), 3)
            dataset_path = Path(directory) / "data.csv"
            dataset_path.write_bytes(b"RAW PRIVATE CANARY")
            dataset = attach(ledger, dataset_path, "Public origin", "Approved note", "dataset")["digest"]
            idea_request = prepare(ledger, "ideate")
            self.assertEqual(len(idea_request["context"]["sources"]), 1)
            self.assertNotIn("CANARY", json.dumps(idea_request))
            self.assertNotIn("datasets", idea_request["context"])
            ideas = {"items": [response_item("ideate", "H1"), response_item("ideate", "H2")]}
            bad = {"items": [{**ideas["items"][0], "source_ids": ["S404"]}, ideas["items"][1]]}
            rejected = submit(ledger, idea_request["request"], bad, "fixture")
            self.assertEqual(rejected["status"], "rejected")
            with self.assertRaisesRegex(ValueError, "not passed validation"):
                prepare(ledger, "critique", previous=rejected["event"])

            api_payload = {"status": "completed", "id": "resp_test", "model": "model-resolved",
                           "output": [{"type": "reasoning"}, {"type": "message", "content": [
                               {"type": "output_text", "text": json.dumps(ideas)}
                           ]}]}
            with mock.patch.dict("os.environ", {"OPENAI_API_KEY": "fixture-credential"}), mock.patch(
                "asrh.workflows.research.urlopen", return_value=io.BytesIO(json.dumps(api_payload).encode()),
            ) as api:
                proposed = run_openai(ledger, idea_request["request"], "fixture-model")
            self.assertEqual(proposed["status"], "complete")
            sent = api.call_args.args[0]
            self.assertEqual(sent.get_header("Authorization"), "Bearer fixture-credential")
            self.assertNotIn(b"fixture-credential", sent.data)
            self.assertFalse(json.loads(sent.data)["store"])
            self.assertNotIn("tools", json.loads(sent.data))
            critique_request = prepare(ledger, "critique", previous=proposed["event"])
            critique = {"items": [{**response_item("critique", "H1"), "verdict": "revise"},
                                  {**response_item("critique", "H2"), "verdict": "drop"}]}
            reviewed = submit(ledger, critique_request["request"], critique, "fixture")
            with mock.patch("asrh.workflows.research.run_openai", side_effect=lambda db, req, model: submit(
                db, req, next(replies), model
            )):
                replies = iter([ideas, critique, ideas, critique])
                rounds = explore(ledger, "fixture-model", revise=True, backend="openai")
            self.assertEqual([row["stage"] for row in rounds], ["ideate", "critique", "ideate", "critique"])
            self.assertTrue(all(row["status"] == "complete" for row in rounds))
            revision = prepare(ledger, "ideate", previous=reviewed["event"])
            self.assertEqual(revision["context"]["revision"]["critique"], critique["items"])
            with self.assertRaisesRegex(ValueError, "dropped candidate"):
                prepare(ledger, "plan", previous=reviewed["event"], candidate="H2")
            plan_request = prepare(ledger, "plan", previous=reviewed["event"], candidate="H1", datasets=[dataset])
            self.assertEqual(plan_request["context"]["datasets"][0]["filename"], "data.csv")
            self.assertNotIn("CANARY", json.dumps(plan_request))
            plan = {"candidate_id": "H1", "source_ids": ["S1"], "paper_sections": ["A", "B", "C", "D"],
                    **{field: "Test value" for field in FIELDS["plan"]}}
            drafted = submit(ledger, plan_request["request"], plan, "fixture")
            self.assertEqual(drafted["status"], "complete")
            self.assertIn("No experiment results", brief(ledger, drafted["event"]))
            chain = trace(ledger, drafted["event"])["events"]
            self.assertIn(dataset, {event["digest"] for event in chain})
            self.assertNotIn("fixture-credential", json.dumps(chain))
