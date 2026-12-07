"""Project recorded literature to an advisory screening role."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from .lab import child_environment
from .ledger import IntegrityError, digest, encode
from .study import record


ROLE = "title_screening"
WORKER = Path(__file__).with_name("screening_worker.py")
REASONS = {
    "likely_exclude": "excluded_topic_match",
    "retrieve_full_text": "inclusion_terms_match",
    "uncertain": "insufficient_title_information",
}


def normalize_rules(rules):
    if not isinstance(rules, dict) or rules.keys() != {"include_groups", "exclude_terms"}:
        raise IntegrityError("Frozen title screening requires inclusion groups and exclusion terms")
    groups, excluded = rules["include_groups"], rules["exclude_terms"]
    if not isinstance(groups, list) or not 1 <= len(groups) <= 10 or not isinstance(excluded, list):
        raise IntegrityError("Invalid title screening rules")
    for terms in [*groups, excluded]:
        if not isinstance(terms, list) or len(terms) > 20 or not all(
            isinstance(term, str) and 1 <= len(term.strip()) <= 120 for term in terms
        ):
            raise IntegrityError("Invalid title screening terms")
    if not all(groups):
        raise IntegrityError("Inclusion groups cannot be empty")
    return {"include_groups": [[term.strip().casefold() for term in group] for group in groups],
            "exclude_terms": [term.strip().casefold() for term in excluded]}


def validate_response(response, ids):
    if not isinstance(response, dict) or response.keys() != {"suggestions"}:
        raise IntegrityError("Invalid screening response envelope")
    suggestions = response["suggestions"]
    if not isinstance(suggestions, list) or len(suggestions) != len(ids):
        raise IntegrityError("The screener must respond to every candidate exactly once")
    for item, candidate_id in zip(suggestions, ids):
        if (not isinstance(item, dict) or item.keys() != {"id", "suggestion", "reason"}
            or item["id"] != candidate_id or not isinstance(item["suggestion"], str)
            or REASONS.get(item["suggestion"]) != item["reason"] or item["suggestion"] not in REASONS):
            raise IntegrityError("Invalid advisory screening suggestion")


def build_request(ledger, protocol_event, search):
    if protocol_event is None or search is None or search["kind"] != "literature_search":
        raise IntegrityError("Screening requires a frozen protocol and a recorded literature search")
    if search["id"] <= protocol_event["id"] or search["payload"].get("status") not in ("complete", "partial"):
        raise IntegrityError("Screening requires a usable search recorded after the current freeze")
    protocol = ledger.json(protocol_event["payload"]["artifacts"]["record"])
    snapshot = ledger.json(search["payload"]["artifacts"]["snapshot"])
    if snapshot.get("query") != protocol.get("query") or snapshot.get("limit") != protocol.get("limit_per_provider"):
        raise IntegrityError("Search query or limit differs from the frozen screening protocol")
    records = snapshot.get("records")
    if not isinstance(records, list) or not 1 <= len(records) <= 40:
        raise IntegrityError("Screening requires between 1 and 40 archived candidates")
    candidates = []
    for index, candidate in enumerate(records, start=1):
        title = candidate.get("title") if isinstance(candidate, dict) else None
        if not isinstance(title, str):
            raise IntegrityError("Screening titles must be text")
        candidates.append({"id": str(index), "title": title[:600]})
    return {"role": ROLE, "rules": normalize_rules(protocol.get("screening")), "candidates": candidates}


def audit_proposal(ledger, document, attachment, prior):
    try:
        request_link, = document["links"]
        received = prior[request_link["event"]]
        input_doc = ledger.json(received["payload"]["artifacts"]["record"])
        source_link, = input_doc["links"]
        protocol = prior[document["protocol"]]
        search = prior[source_link["event"]]
        request = ledger.json(received["payload"]["artifacts"]["attachment"])
        response = ledger.json(attachment)
    except (KeyError, TypeError, ValueError) as exc:
        raise IntegrityError("Screening evidence has incomplete provenance") from exc
    if (received["name"] != "evidence" or input_doc.get("protocol") != document["protocol"]
        or received["kind"] != "study_record" or request_link.get("artifact") != "attachment"
        or source_link.get("artifact") != "snapshot" or source_link.get("pointer") != "/records"
        or input_doc.get("worker_sha256") != document.get("worker_sha256")
        or request != build_request(ledger, protocol, search)):
        raise IntegrityError("Screening evidence does not match the role projection")
    if isinstance(response, dict) and response.get("status") == "complete":
        validate_response({key: value for key, value in response.items() if key != "status"},
                          [item["id"] for item in request["candidates"]])
    elif (not isinstance(response, dict) or response.keys() != {"status", "error"}
          or response["status"] != "failed" or not isinstance(response["error"], str)):
        raise IntegrityError("Invalid archived screening result")
    return response


def screen(ledger, search_digest):
    events = ledger.events()
    state = ledger.audit(events=events).get("study_records", {})
    index = {event["digest"]: event for event in events}
    protocol_digest = state.get("current_protocol")
    request = build_request(ledger, index.get(protocol_digest), index.get(search_digest))
    source = WORKER.read_bytes()
    input_bytes = encode(request)
    common = {"kind": "evidence", "actor": "ASRH offline screener", "protocol": protocol_digest,
              "source": "ASRH offline title-screening worker v1", "worker_sha256": digest(source)}
    received = record(ledger, {**common, "description": "Exact role input sent to the screening worker.",
                               "locator": "Worker standard input",
                               "links": [{"event": search_digest, "artifact": "snapshot",
                                          "locator": "Ordered archived candidates", "pointer": "/records"}]},
                      attachment=input_bytes)["digest"]
    failure = None
    try:
        with tempfile.TemporaryDirectory(prefix="asrh-screening-") as directory:
            script = Path(directory) / "worker.py"
            script.write_bytes(source)
            result = subprocess.run(
                [sys.executable, "-I", "-S", str(script)], cwd=directory, env=child_environment(),
                input=input_bytes, capture_output=True, timeout=15, check=True,
            )
        if len(result.stdout) > 16_384:
            raise IntegrityError("Screening output exceeds its size limit")
        response = json.loads(result.stdout)
        validate_response(response, [candidate["id"] for candidate in request["candidates"]])
        output = {"status": "complete", **response}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        failure = type(exc).__name__
        output = {"status": "failed", "error": failure}
    saved = record(ledger, {**common, "description": "Title-screening suggestions or execution failure.",
                            "role_output": ROLE, "locator": "Structured worker response",
                            "links": [{"event": received, "artifact": "attachment",
                                       "locator": "Exact role input"}]}, attachment=encode(output))
    return {"request": received, "proposal": saved["digest"], **output}
