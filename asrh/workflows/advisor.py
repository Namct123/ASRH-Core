"""Local research guidance and an explicit handoff to the virtual laboratory."""

from contextlib import closing

from . import research
from .campaign import Campaign, load_config, protocol_for, validate_config
from .lab import TOOLS
from .ledger import IntegrityError, Ledger, digest, encode
from .local_test import METHODS


CATEGORY = "research-guidance"
ARS = "https://github.com/Imbad0202/academic-research-skills"
GUIDES = {
    "advise": {
        "workflow": "deep-research",
        "skills": ["hypothesis-generation", "hypothesis-reflection", "research-gap-analysis"],
        "checks": ["Define the population, unit of analysis and practical constraint.",
                   "Compare a plausible competing explanation and specify evidence that could distinguish it.",
                   "Treat novelty as provisional until the closest full texts are compared."],
    },
    "resources": {
        "workflow": "deep-research",
        "skills": ["literature-discovery", "citation-verification"],
        "checks": ["Record the query and coverage.",
                   "Check source versions, access, license and data dictionary before reuse.",
                   "Verify claims against a specific source passage."],
    },
    "test": {
        "workflow": "experiment-agent",
        "skills": ["experimental-design", "baseline-implementation", "scientific-falsification",
                   "reproducibility-auditing"],
        "checks": ["Freeze data splits, unit, baseline and decision criterion before development.",
                   "Declare the result that would falsify the hypothesis and preserve unsuccessful runs.",
                   "Replay from archived inputs and inspect the raw results."],
    },
    "simulate": {
        "workflow": "experiment-agent",
        "skills": ["mathematical-modeling", "numerical-convergence-analysis", "simulation-execution",
                   "uncertainty-quantification"],
        "checks": ["State the physical or mathematical assumptions and label all simulation outcomes as virtual.",
                   "Separate solver sensitivity from independent validation of the modeled phenomenon.",
                   "Freeze scenarios, reference solution, units and acceptance threshold before running."],
    },
}


def _simulation(config):
    config = validate_config(config)
    execution = config["execution"]
    lab = TOOLS[execution["simulator"]]
    blockers = []
    versions = {}
    if execution["sandbox_required"]:
        blockers.append("The registered laboratory does not supply the requested verified sandbox.")
    else:
        try:
            versions = lab.environment()
        except ValueError as exc:
            blockers.append(str(exc))
    return {"scope": "virtual registered differential-drive campaign", "adapter": lab.name,
            "config": config, "config_sha256": digest(encode(config)),
            "worker_sha256": digest(lab.source_bytes()), "dependencies": versions,
            "protocol": protocol_for(config["study"]),
            "status": "blocked" if blockers else "runtime_ready", "blockers": blockers}


def guide(ledger, intent, *, query=None, plan=None, config=None):
    if intent not in GUIDES or (config is not None and intent != "simulate"):
        raise IntegrityError("Choose a research intent and supply a simulation config only for simulate")
    protocol, doc, index = research._current(ledger)
    pr = protocol["digest"]
    domain = doc["research"]["domain"]
    selected = GUIDES[intent]
    links = []
    details = {"intent": intent, "topic": doc["question"], "domain": domain,
               "constraints": doc["research"]["constraints"], "method_scope": research.METHODS[domain],
               "workflow_reference": {"repo": ARS, "workflow": selected["workflow"]},
               "skills": selected["skills"], "checks": selected["checks"], "actions": []}
    actions = details["actions"]
    if plan is not None:
        _, payload = research._completed(ledger, index, plan, pr, "plan")
        status, receipt, full_text = research._content_status(ledger, index, pr, plan)
        details["plan"] = {"event": plan, "working_title": payload["working_title"],
                           "content_status": status, "full_text_check": full_text}
        links.append(research._link(plan, "attachment", "Archived draft", "/response"))
        if receipt:
            links.append(research._link(receipt, "attachment", "Source content check", "/result"))
        if status != "pass" or not full_text:
            actions.append("Check source support before sending the draft for review.")
    if intent == "resources" or query is not None:
        snapshot = research.collect_local(ledger, query=query, limit=8, include_full_text=True)
        details["local_search"] = {k: snapshot[k] for k in ("digest", "query", "providers", "records")}
        details["suggested_searches"] = doc["research"]["queries"]
        links.append(research._link(snapshot["digest"], "snapshot", "Local resource search"))
        if not snapshot["records"]:
            actions.append("Attach local sources, or explicitly search Crossref and OpenAlex with research collect.")
    if intent == "advise" and plan is None:
        actions.append("Use research prepare ideate, followed by critique, before drafting a plan.")
    elif intent == "test":
        details["experiment_methods"] = list(METHODS)
        actions.append("After scientific review, freeze the selected protocol with experiment freeze or study record.")
    elif intent == "simulate":
        if config is None:
            actions.append("Use a trusted project-specific worker with experiment freeze, or provide a registered campaign config for preflight.")
        else:
            details["simulation"] = _simulation(load_config(config))
            if details["simulation"]["status"] == "runtime_ready":
                actions.append("Confirm that the registered virtual campaign addresses the intended question before using research simulate.")
    saved = research._save(ledger, pr, CATEGORY, "Local research guidance.", encode(details), links)
    return {"event": saved["digest"], **details}


def simulate(ledger, guide_event, target, steps):
    protocol, _, index = research._current(ledger)
    pr = protocol["digest"]
    _, attachment = research._entry(ledger, index, guide_event, pr, CATEGORY)
    guidance = ledger.json(attachment)
    saved = guidance.get("simulation")
    if guidance.get("intent") != "simulate" or not isinstance(saved, dict) or saved.get("status") != "runtime_ready":
        raise IntegrityError("Use a successful simulation preflight receipt from this research brief")
    if "plan" in guidance:
        plan = guidance["plan"]["event"]
        research._completed(ledger, index, plan, pr, "plan")
        status, _, full_text = research._content_status(ledger, index, pr, plan)
        if status != "pass" or not full_text:
            raise IntegrityError("Resolve the linked plan's source check before launching its simulation")
    fresh = _simulation(saved["config"])
    if fresh != saved:
        raise IntegrityError("The simulation environment or worker changed. Repeat the preflight.")
    if type(steps) is not int or steps < 1:
        raise IntegrityError("Simulation steps must be positive")
    target = target.resolve()
    if target == ledger.root or target.exists():
        raise IntegrityError("Choose a fresh simulation workspace directory")
    target.mkdir(parents=True, exist_ok=False)
    link = [research._link(guide_event, "attachment", "Virtual simulation preflight", "/simulation")]
    with closing(Ledger(target, create=True)) as simulation:
        try:
            with simulation.writer():
                campaign = Campaign(simulation)
                campaign.initialize(saved["config"], expected_source_sha256=saved["worker_sha256"])
                state = campaign.run(limit=steps)
        except (OSError, ValueError) as exc:
            research._save(ledger, pr, "research-simulation-launch", "Failed virtual simulation launch.",
                           encode({"workspace": str(target), "virtual": True, "state": simulation.state(),
                                   "error": str(exc)}), link)
            raise
        output = {"workspace": str(target), "virtual": True, "adapter": saved["adapter"],
                  "worker_sha256": saved["worker_sha256"], "state": state, **simulation.audit()}
    event = research._save(ledger, pr, "research-simulation-launch", "Virtual simulation handoff.", encode(output), link)
    return {"event": event["digest"], **output}
