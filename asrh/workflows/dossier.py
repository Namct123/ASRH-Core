"""Reopen a research dossier from one audited journal snapshot."""

from .content_check import CATEGORY as CONTENT_CHECK
from .fulltext import EXTRACT
from .ledger import IntegrityError
from .local_test import PREFIX
from .research import STAGES
from .study import trace


def _step(code, reason, command, event, *, human=False):
    return {"code": code, "reason": reason, "command": command, "event": event, "human_review": human}


def _research_state(ledger, records, searches, protocol, brief):
    stages, requests, responses, checks, guidance = {}, {}, {}, {}, {}
    materials = []
    for event, doc, ref in records:
        if doc["protocol"] != protocol:
            continue
        category = doc.get("research_category")
        if category in ("source-note", "dataset", EXTRACT):
            resource = {key: doc[key] for key in ("library_item", "library_resource") if key in doc}
            materials.append({"event": event, "kind": category, "name": doc.get("filename"), **resource})
        if category in {f"research-{stage}-response" for stage in STAGES}:
            stage = category.split("-")[1]
            payload = ledger.json(ref)
            request = doc["links"][0]["event"]
            responses[request] = {"event": event, "status": payload["status"], "reason": payload.get("reason")}
            if payload["status"] == "complete":
                number = STAGES.index(stage)
                if number:
                    parent = stages.get(STAGES[number - 1])
                    if not parent or requests.get(request, {}).get("previous") != parent["event"]:
                        continue
                for later in STAGES[number + 1:]:
                    stages.pop(later, None)
                stages[stage] = {"event": event, "response": payload["response"]}
        elif category in {f"research-{stage}-request" for stage in STAGES}:
            stage = category.split("-")[1]
            first = next(iter(doc["links"]), {})
            previous = first.get("event") if stage != "ideate" or first.get("locator") == "Prior critique for revision" else None
            requests[event] = {"event": event, "stage": stage, "previous": previous}
        elif category == CONTENT_CHECK:
            result = ledger.json(ref)["result"]
            checks[result["plan"]] = {"event": event, "status": result["status"],
                                      "full_text": "statements" in result, "findings": result["findings"]}
        elif category in ("research-guidance", "research-simulation-launch"):
            receipt = ledger.json(ref)
            if category == "research-simulation-launch":
                guidance["launch"] = {"event": event, **receipt}
            elif receipt.get("intent") == "simulate" and "simulation" in receipt:
                preflight = receipt["simulation"]
                guidance["preflight"] = {"event": event, "status": preflight["status"],
                                         "blockers": preflight["blockers"], "adapter": preflight["adapter"]}

    plan = stages.get("plan")
    notes = [row for row in materials if row["kind"] == "source-note"]
    available_searches = [row for row in searches if row["records"]]
    if plan:
        plan["source_check"] = checks.get(plan["event"])
        check = plan["source_check"]
        if check and check["status"] == "held":
            step = _step("source_check_held", "Resolve the findings against their archived sources.",
                         f"research check-content {plan['event']} manifest.json", check["event"], human=True)
        elif not check or (brief.get("source_review") == "full-text" and not check["full_text"]):
            step = _step("needs_source_check", "Verify the draft against archived passages.",
                         f"research check-content {plan['event']} manifest.json", plan["event"], human=True)
        else:
            step = _step("needs_human_review", "Review the checked plan before freezing an experiment.",
                         f"research brief {plan['event']} --for-review", check["event"], human=True)
    elif "critique" in stages:
        critique = stages["critique"]
        can_plan = any(item["verdict"] != "drop" for item in critique["response"]["items"])
        step = _step("choose_candidate" if can_plan else "revise_candidates",
                     "Choose a candidate to plan." if can_plan else "The critique dropped all candidates.",
                     f"research prepare plan --previous {critique['event']} --candidate ID" if can_plan
                     else f"research prepare ideate --previous {critique['event']}",
                     critique["event"], human=True)
    elif "ideate" in stages:
        step = _step("needs_critique", "Test the competing explanations before planning.",
                     f"research prepare critique --previous {stages['ideate']['event']}", stages["ideate"]["event"])
    elif available_searches or notes:
        anchor, option = (available_searches[-1], "--search") if available_searches else (notes[-1], "--material")
        step = _step("ready_for_ideation", "Prepare ideas from the archived discovery material.",
                     f"research prepare ideate {option} {anchor['event']}", anchor["event"])
    else:
        latest = searches[-1] if searches else None
        step = _step("needs_sources", "No usable sources were archived by the recorded searches." if latest else
                     "The brief has no sources selected for ideation. Search or attach material.",
                     "research guide resources", latest["event"] if latest else protocol)
    waiting = {"ready_for_ideation": ("ideate", None),
               "needs_critique": ("critique", stages.get("ideate", {}).get("event")),
               "choose_candidate": ("plan", stages.get("critique", {}).get("event")),
               "revise_candidates": ("ideate", stages.get("critique", {}).get("event"))}
    pending = next((entry for entry in reversed(list(requests.values()))
                    if (entry["stage"], entry["previous"]) == waiting.get(step["code"])), None)
    if pending:
        response = responses.get(pending["event"])
        failed = response is not None and response["status"] != "complete"
        reason = (response["reason"] or "Inspect the archived model response.") if failed else (
            f"The {pending['stage']} request is ready."
        )
        step = _step("review_model_response" if failed else "model_request_pending",
                     reason,
                     f"research run {pending['event']} --model MODEL", response["event"] if failed else pending["event"],
                     human=failed)
    if not plan and "launch" in guidance:
        launch = guidance["launch"]
        failed = "error" in launch or launch.get("state") in ("FAILED", "BLOCKED", "BUDGET_EXHAUSTED")
        step = _step("simulation_failed" if failed else "simulation_handoff",
                     "Inspect the recorded virtual simulation handoff.",
                     f"study trace {launch['event']}", launch["event"], human=failed)
    elif not plan and "preflight" in guidance:
        preflight = guidance["preflight"]
        ready = preflight["status"] == "runtime_ready"
        step = _step("simulation_ready" if ready else "simulation_preflight_blocked",
                     "Confirm that the registered virtual campaign fits your question." if ready
                     else "Resolve the recorded simulation preflight blockers.",
                     f"research simulate {preflight['event']} --target NEW_WORKSPACE" if ready
                     else f"study trace {preflight['event']}", preflight["event"], human=True)
    return {"brief": {"event": protocol, **brief}, "searches": searches, "materials": materials,
            "stages": stages, "pending_request": pending, "simulation": guidance, "next": step}


def reopen(ledger, *, include_trace=False):
    events = ledger.events()
    audit = ledger.audit(events=events)
    state = audit.get("study_records", {})
    current = state.get("current_protocol")
    if current is None:
        raise IntegrityError("Initialize or freeze a study before reopening its dossier")
    protocols, records, searches = {}, [], {}
    for row in events:
        kind, name, key, payload = (row[k] for k in ("kind", "name", "digest", "payload"))
        artifacts = payload.get("artifacts", {})
        if kind == "study_record" and name in ("protocol", "evidence"):
            doc = ledger.json(artifacts["record"])
            if name == "protocol":
                protocols[key] = doc
            else:
                records.append((key, doc, artifacts.get("attachment")))
        elif kind == "literature_search" and "research_protocol" in payload:
            snapshot = ledger.json(artifacts["snapshot"])
            searches.setdefault(payload["research_protocol"], []).append({
                "event": key, "provider": name, "query": snapshot["query"],
                "status": payload["status"], "records": len(snapshot["records"]),
            })

    frozen = protocols[current]
    version = current
    while version and "research" not in protocols[version]:
        version = protocols[version].get("parent")
    discovery = (_research_state(ledger, records, searches.get(version, []), version,
                                 protocols[version]["research"]) if version else None)
    runs = []
    for event, doc, artifact in records:
        role = doc.get("local_test_role")
        if role in (PREFIX + "failure", PREFIX + "result", PREFIX + "replay"):
            receipt = ledger.json(artifact)
            summary = {key: receipt[key] for key in ("stage", "failure", "verdict", "byte_identical")
                       if key in receipt}
            runs.append({"event": event, "protocol": doc["protocol"], "kind": role.removeprefix(PREFIX), **summary})
    active_runs = [row for row in runs if row["protocol"] == current]
    gates = state.get("workflow")
    pending = gates["gates"][len(gates["passed"]):] if gates else []
    if active_runs and active_runs[-1]["kind"] == "failure":
        failure = active_runs[-1]
        step = _step("run_failed", f"{failure['stage']}: {failure['failure']}",
                     f"study trace {failure['event']}", failure["event"], human=True)
    elif pending:
        gate = pending[0]
        human = gate.get("authority") == "human"
        anchor = gates["passed"][-1]["event"] if gates["passed"] else current
        step = _step("pending_workflow_gate", f"Pending gate: {gate['id']}",
                     "study approve-screening" if human else "study record", anchor, human=human)
    elif active_runs:
        latest = active_runs[-1]
        mismatch = latest.get("byte_identical") is False
        step = _step("replay_mismatch" if mismatch else "review_result",
                     "The replay diverged from the original." if mismatch else "Review the archived experiment result.",
                     f"experiment trace {latest['event']}", latest["event"], human=True)
    elif "local_test" in frozen:
        step = _step("ready_to_run", "The current local experiment protocol is frozen.",
                     "experiment run --setup SETUP_FILE" if "setup_sha256" in frozen["local_test"]
                     else "experiment run --train TRAIN_FILE", current)
    elif discovery and current == version:
        step = discovery["next"]
    else:
        step = _step("review_protocol", "Review the current study protocol and its evidence.",
                     f"study trace {current}", current, human=True)

    result = {"workspace": str(ledger.root), "journal_head": audit["journal_head"],
              "topic": protocols[version]["question"] if version else frozen["question"],
              "protocol": {"event": current, "version": state["version"],
                                                         "record": frozen},
              "discovery": discovery, "workflow": gates, "runs": runs, "next": step}
    if include_trace:
        result["trace"] = trace(ledger, step["event"], events=events)
        if step["code"] == "run_failed":
            attachment = result["trace"]["events"][-1]["payload"]["artifacts"]["attachment"]
            stderr = ledger.json(attachment).get("stderr", "")
            result["trace"]["stderr_preview"] = bytes.fromhex(stderr[:8192]).decode("utf-8", errors="replace")
    return result
