"""Frozen research protocols and auditable claim-to-evidence links."""

import re

from .ledger import IntegrityError, encode


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _is_pointer(pointer):
    return (isinstance(pointer, str) and (not pointer or pointer.startswith("/"))
            and not re.search(r"~(?![01])", pointer))


def _point(ledger, artifact, pointer):
    if not _is_pointer(pointer):
        raise IntegrityError("Invalid JSON pointer in evidence link")
    try:
        value = ledger.json(artifact)
        for token in pointer.split("/")[1:]:
            token = token.replace("~1", "/").replace("~0", "~")
            if isinstance(value, list) and re.fullmatch(r"0|[1-9][0-9]*", token):
                value = value[int(token)]
            elif isinstance(value, dict):
                value = value[token]
            else:
                raise TypeError
        return value
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        raise IntegrityError("Evidence pointer does not resolve in the linked JSON artifact") from exc


def _workflow(document):
    gates = document.get("workflow", [])
    if not isinstance(gates, list):
        raise IntegrityError("Protocol workflow must be an ordered list")
    ids = set()
    for gate in gates:
        if not isinstance(gate, dict) or not _text(gate.get("id")) or gate.get("requires") not in ("evidence", "claim"):
            raise IntegrityError("Each workflow gate requires an id and an evidence or claim requirement")
        if gate["id"] in ids:
            raise IntegrityError("Workflow gate ids must be unique")
        ids.add(gate["id"])
        if "authority" in gate and (gate["authority"] != "human" or gate["requires"] != "evidence"):
            raise IntegrityError("A human screening gate requires evidence and human authority")
        checks = gate.get("expect", {})
        if not isinstance(checks, dict) or not all(map(_is_pointer, checks)):
            raise IntegrityError("Workflow expectations must map JSON pointers to values")
    return {"gates": gates, "passed": [], "failed_attempts": 0}


def _checkpoint(ledger, document, payload, prior, head, workflow):
    if head[0] is None or document.get("protocol") != head[0] or payload.get("protocol") != head[0]:
        raise IntegrityError("A checkpoint requires the current frozen protocol")
    gates, passed = workflow["gates"], workflow["passed"]
    if len(passed) == len(gates) or document.get("gate") != gates[len(passed)]["id"]:
        raise IntegrityError("A checkpoint must address the next workflow gate")
    gate = gates[len(passed)]
    links = document.get("links")
    if not isinstance(links, list) or len(links) != 1 or not isinstance(links[0], dict):
        raise IntegrityError("A checkpoint requires exactly one supporting link")
    link = links[0]
    if not all(_text(link.get(key)) for key in ("event", "artifact", "locator")):
        raise IntegrityError("A checkpoint link requires an event, artifact and locator")
    target = prior.get(link["event"])
    if not _is_record(target, gate["requires"]) or target["payload"]["protocol"] != head[0]:
        raise IntegrityError("Checkpoint support must match the gate and frozen protocol")
    artifact = target["payload"]["artifacts"].get(link["artifact"])
    if artifact is None or "attachment" in payload["artifacts"]:
        raise IntegrityError("A checkpoint must reference an existing artifact")
    if "pointer" in link:
        _point(ledger, artifact, link["pointer"])
    expected = gate.get("expect", {})
    outcome = document.get("outcome")
    if outcome not in ("pass", "fail") or not _text(document.get("description")):
        raise IntegrityError("A checkpoint requires a pass or fail outcome and a reason")
    if expected:
        comparisons = [encode(_point(ledger, artifact, pointer)) == encode(value)
                       for pointer, value in expected.items()]
        if (outcome == "pass") != all(comparisons):
            raise IntegrityError("Checkpoint outcome disagrees with frozen expectations")
    if payload.get("previous_gate") != (passed[-1]["event"] if passed else None):
        raise IntegrityError("Checkpoint does not link to the previous passed gate")
    if gate.get("authority") == "human":
        _human_screening(ledger, document, payload, prior, target)
    elif "authority" in payload:
        raise IntegrityError("This gate does not accept human screening approval")


def _human_screening(ledger, document, payload, prior, target):
    from .screening import ROLE, audit_proposal

    if payload.get("authority") != "human" or document.get("attested") is not True:
        raise IntegrityError("This gate requires the human screening approval command and attestation")
    target_doc = ledger.json(target["payload"]["artifacts"]["record"])
    previous = prior.get(payload["previous_gate"])
    if target_doc.get("role_output") != ROLE or previous is None:
        raise IntegrityError("Human approval must reference the preceding screening proposal")
    previous_doc = ledger.json(previous["payload"]["artifacts"]["record"])
    if previous_doc["links"][0]["event"] != target["digest"]:
        raise IntegrityError("Human approval must use the proposal accepted by the preceding gate")
    proposal = audit_proposal(ledger, target_doc, target["payload"]["artifacts"].get("attachment"), prior)
    if proposal["status"] != "complete":
        raise IntegrityError("Human review requires a completed screening proposal")
    review = document.get("review")
    if not isinstance(review, dict) or review.keys() != {"decisions"} or not isinstance(review["decisions"], list):
        raise IntegrityError("Human review requires a list of decisions")
    ids = set()
    for decision in review["decisions"]:
        if (not isinstance(decision, dict) or decision.keys() != {"id", "decision", "reason"}
            or not _text(decision["id"]) or decision["id"] in ids or not _text(decision["reason"])
            or decision["decision"] not in ("retrieve_full_text", "exclude", "uncertain")):
            raise IntegrityError("Each human screening decision needs a unique candidate, verdict and reason")
        ids.add(decision["id"])
    if ids != {item["id"] for item in proposal["suggestions"]}:
        raise IntegrityError("Human review must cover every candidate exactly once")


def _validate_role_output(ledger, document, payload, prior, *, verify_source=False):
    from .fulltext import EXTRACT, audit_extract

    if document.get("research_category") == EXTRACT:
        if document.get("kind") != "evidence" or "attachment" not in payload["artifacts"]:
            raise IntegrityError("Full-text extract must be attached evidence")
        audit_extract(ledger, document, payload["artifacts"]["attachment"], prior, verify_source=verify_source)
    if "role_output" in document:
        from .screening import ROLE, audit_proposal
        if document.get("kind") != "evidence" or document["role_output"] != ROLE:
            raise IntegrityError("Unknown screening role output")
        audit_proposal(ledger, document, payload["artifacts"].get("attachment"), prior)
    if document.get("research_category") == "research-content-check":
        from .content_check import audit_receipt
        if document.get("kind") != "evidence":
            raise IntegrityError("A content check receipt must be evidence")
        audit_receipt(ledger, document, payload["artifacts"].get("attachment"), prior)
    if "local_test_role" in document:
        from .local_test import audit_receipt

        if document.get("kind") != "evidence" or "attachment" not in payload["artifacts"]:
            raise IntegrityError("Local experiment records require attached evidence")
        audit_receipt(ledger, document, payload["artifacts"]["attachment"], prior)
    if document.get("research_category") == "library-item":
        from .library import audit_item

        if document.get("kind") != "evidence" or "attachment" not in payload["artifacts"]:
            raise IntegrityError("A library item requires attached catalog metadata")
        audit_item(ledger, document, payload["artifacts"]["attachment"], prior)


def _validate(ledger, document, event, prior, head, observed, workflow):
    if not isinstance(document, dict) or not _text(document.get("actor")):
        raise IntegrityError("A study record requires an actor")
    kind = document.get("kind")
    payload = event["payload"]
    if event["name"] != kind or payload.get("schema_version") != 1:
        raise IntegrityError("Invalid study record type or schema version")

    if kind == "protocol":
        if "local_test" in document:
            from .local_test import settings

            settings(document)
        if payload["artifacts"].keys() != {"record"}:
            raise IntegrityError("A protocol is frozen from its JSON record")
        if any(not _text(document.get(key)) for key in ("question", "design", "unit_of_analysis")):
            raise IntegrityError("A protocol requires a question, design and unit of analysis")
        for key in ("data_sources", "decision_criteria", "freeze_points"):
            values = document.get(key)
            if not isinstance(values, list) or not values or not all(map(_text, values)):
                raise IntegrityError(f"A protocol requires a nonempty {key} list")
        parent, version = head
        if document.get("parent") != parent or (parent is not None and not _text(document.get("reason"))):
            raise IntegrityError("An amendment requires the current protocol digest and a reason")
        if payload.get("version") != version + 1 or payload.get("after_observations") is not observed:
            raise IntegrityError("Protocol version or observation history differs from the journal")
        _workflow(document)
        return
    if kind == "checkpoint":
        _checkpoint(ledger, document, payload, prior, head, workflow)
        return

    if kind not in ("evidence", "claim") or not _text(document.get("description")):
        raise IntegrityError("Use an evidence or claim record with a description")
    protocol = document.get("protocol")
    if not _text(protocol) or not _is_record(prior.get(protocol), "protocol"):
        raise IntegrityError("An evidence or claim record requires a prior frozen protocol")
    attachment = "attachment" in payload["artifacts"]
    links = document.get("links", [])
    if not isinstance(links, list) or (not links and (kind == "claim" or not attachment)):
        raise IntegrityError("A claim requires evidence links; evidence requires a link or attachment")
    if attachment and (kind != "evidence" or not all(_text(document.get(key)) for key in ("source", "locator"))):
        raise IntegrityError("An attachment requires an evidence source and locator")
    if kind == "claim" and document.get("timing") not in ("preplanned", "exploratory"):
        raise IntegrityError("A claim requires preplanned or exploratory timing")
    for link in links:
        if not isinstance(link, dict) or not all(_text(link.get(key)) for key in ("event", "artifact", "locator")):
            raise IntegrityError("Each link requires an event digest, artifact name and locator")
        target = prior.get(link["event"])
        if target is None or link["artifact"] not in target["payload"].get("artifacts", {}):
            raise IntegrityError("Evidence link does not point to a prior event artifact")
        if kind == "claim" and not _is_record(target, "evidence"):
            raise IntegrityError("Claims link to evidence records")
        if target["kind"] == "study_record" and (
            target["name"] != "evidence" or target["payload"]["protocol"] != protocol
        ):
            raise IntegrityError("Evidence links must use evidence from the same frozen protocol")
        if "pointer" in link:
            _point(ledger, target["payload"]["artifacts"][link["artifact"]], link["pointer"])
    if payload.get("protocol") != protocol:
        raise IntegrityError("Recorded protocol differs from the record")


def _is_record(event, kind):
    return event is not None and event["kind"] == "study_record" and event["name"] == kind


def audit_records(ledger, events):
    prior = {}
    head = (None, 0)
    observed = False
    workflow = _workflow({})
    counts = {"protocols": 0, "evidence": 0, "claims": 0}
    for event in events:
        if event["kind"] == "study_record":
            payload = event["payload"]
            if "record" not in payload.get("artifacts", {}):
                raise IntegrityError("Study event is missing its record artifact")
            document = ledger.json(payload["artifacts"]["record"])
            _validate(ledger, document, event, prior, head, observed, workflow)
            _validate_role_output(ledger, document, payload, prior)
            if event["name"] == "protocol":
                head = (event["digest"], payload["version"])
                workflow = _workflow(document)
                counts["protocols"] += 1
            elif event["name"] == "checkpoint":
                if document["outcome"] == "pass":
                    workflow["passed"].append({"gate": document["gate"], "event": event["digest"]})
                else:
                    workflow["failed_attempts"] += 1
            else:
                observed = True
                counts["evidence" if event["name"] == "evidence" else "claims"] += 1
        elif event["kind"] == "literature_search":
            observed |= event["payload"].get("status") in ("complete", "partial")
        prior[event["digest"]] = event
    return head, observed, counts, workflow


def record(ledger, document, *, attachment=None):
    return _record(ledger, document, attachment=attachment)


def approve_screening(ledger, *, gate, protocol, proposal, signer, attested, review, reason, outcome):
    if attested is not True or not _text(signer):
        raise IntegrityError("Human screening approval requires an explicit signer and attestation")
    return _record(ledger, {
        "kind": "checkpoint", "protocol": protocol, "gate": gate, "actor": signer,
        "outcome": outcome, "description": reason, "attested": True, "review": review,
        "links": [{"event": proposal, "artifact": "attachment", "locator": "Advisory screening proposal"}],
    }, authority="human")


def _record(ledger, document, *, attachment=None, authority=None):
    if not isinstance(document, dict) or document.get("kind") not in ("protocol", "evidence", "claim", "checkpoint"):
        raise IntegrityError("Expected a protocol, evidence, claim or checkpoint JSON record")
    kind = document["kind"]
    with ledger.writer():
        events = ledger.events()
        study = ledger.audit(events=events).get("study_records", {})
        head = (study.get("current_protocol"), study.get("version", 0))
        observed = study.get("observations_recorded", any(
            event["kind"] == "literature_search" and event["payload"].get("status") in ("complete", "partial")
            for event in events
        ))
        workflow = study.get("workflow", _workflow({}))
        artifacts = {"record": None}
        if attachment is not None:
            artifacts["attachment"] = None
        payload = {"schema_version": 1, "artifacts": artifacts}
        if kind == "protocol":
            payload.update(version=head[1] + 1, after_observations=observed)
        else:
            payload["protocol"] = document.get("protocol")
        if kind == "checkpoint":
            passed = workflow["passed"]
            payload["previous_gate"] = passed[-1]["event"] if passed else None
            if authority is not None:
                payload["authority"] = authority
        prior = {event["digest"]: event for event in events}
        _validate(ledger, document, {"name": kind, "payload": payload},
                  prior, head, observed, workflow)
        artifacts["record"] = ledger.object(document)
        if attachment is not None:
            artifacts["attachment"] = ledger.put(attachment)
        _validate_role_output(ledger, document, payload, prior, verify_source=True)
        digest = ledger.append("study_record", kind, payload)
        return {"digest": digest, "kind": kind, **payload}


def trace(ledger, digest, *, events=None):
    events = ledger.events() if events is None else events
    ledger.audit(events=events)
    index = {event["digest"]: event for event in events}
    if digest not in index or index[digest]["kind"] not in ("study_record", "literature_search"):
        raise IntegrityError("No study or literature record with that digest")
    chain = {}
    pending = [digest]
    while pending:
        key = pending.pop()
        if key in chain:
            continue
        event = index[key]
        artifacts = event["payload"]["artifacts"]
        node = {**event, "artifact_paths": {
            name: str(ledger.root / "objects" / ref[:2] / ref) for name, ref in artifacts.items()
        }}
        if event["kind"] == "study_record":
            document = ledger.json(artifacts["record"])
            node["record"] = document
            if event["name"] == "protocol":
                parent = document.get("parent")
            else:
                pending.extend(link["event"] for link in document.get("links", []))
                node["resolved_pointers"] = [
                    {"link": link, "value": _point(
                        ledger, index[link["event"]]["payload"]["artifacts"][link["artifact"]], link["pointer"]
                    )}
                    for link in document.get("links", []) if "pointer" in link
                ]
                parent = document["protocol"]
                if event["payload"].get("previous_gate") is not None:
                    pending.append(event["payload"]["previous_gate"])
            if parent is not None:
                pending.append(parent)
        elif event["payload"].get("research_protocol") in index:
            pending.append(event["payload"]["research_protocol"])
        chain[key] = node
    return {"root": digest, "events": sorted(chain.values(), key=lambda event: event["id"])}
