"""Command-line surface for a local ASRH campaign."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from .agents import ROLES
from .campaign import Campaign, STAGES, TERMINAL, load_config, protocol_for
from .lab import TOOLS, child_environment
from .ledger import IntegrityError, Ledger, encode

PROJECT = Path(__file__).resolve().parents[2]
SKILLS = PROJECT / ".agents" / "skills"
BENCHMARKS = (
    "valid hand-calculated fixture", "known-invalid claim", "equation error",
    "pseudoreplication", "split leakage", "fabricated artifact", "citation mismatch",
    "raw artifact tampering", "physically impossible output", "failed reproduction",
)


def dump(value):
    print(json.dumps(value, indent=2, sort_keys=True))


def health():
    return {"python": platform.python_version(), "os": platform.platform(),
            "executables": {key: bool(shutil.which(key)) for key in ("docker", "podman", "codex", "tectonic")},
            "optional_libraries": {key: importlib.util.find_spec(key) is not None
                                   for key in ("numpy", "mujoco", "scipy", "sympy")},
            "offline_provider": "ready", "git_available": bool(shutil.which("git")),
            "trusted_lab": list(TOOLS), "sqlite": sqlite3.sqlite_version}


def snapshot(campaign):
    ledger = campaign.ledger
    stages = ledger.events("stage")
    starts = ledger.events("job_start")
    ends = ledger.events("job_end")
    complete_ids = {row["name"] for row in ends}
    info = {
        "campaign": campaign.config["project"]["name"], "state": ledger.state(),
        "demo": campaign.config["execution"]["provider"] == "offline",
        "paused": bool((ledger.latest("control", "pause") or {}).get("paused")),
        "stages": [event["name"] for event in stages],
        "gates": {f"G{i}": campaign.gate(f"G{i}") for i in range(9)},
        "active_jobs": [row["name"] for row in starts if row["name"] not in complete_ids],
        "experiments": [{k: v for k, v in row["payload"].items() if k != "artifacts"}
                        | {"id": row["name"]} for row in ends],
        "budget": {"limits": campaign.config["budget"],
                   "jobs_reserved": len(starts),
                   "lab_seconds_reserved": sum(row["payload"]["time_reservation_s"] for row in starts),
                   "cpu_seconds_observed": sum(row["payload"].get("cpu_seconds", 0) for row in ends)},
        "manuscript_versions": [e["name"] for e in stages if "latex" in e["payload"]["artifacts"]],
        "next_stage": STAGES[len(stages)] if ledger.state() not in TERMINAL else None,
        "running_agents": [],
    }
    for stage, artifact in (("HYPOTHESIS_TOURNAMENT", "tournament"), ("EVIDENCE_VERIFICATION", "claim"),
                            ("INDEPENDENT_REPRODUCTION", "reproduction"),
                            ("INDEPENDENT_PEER_REVIEW", "reviews"), ("PROTOCOL_FROZEN", "protocol")):
        if ledger.latest("stage", stage):
            info[artifact] = campaign.value(stage, artifact)
    info["evidence"] = ledger.audit()
    return info


def manuscript(campaign):
    stage = "REVISION" if campaign.ledger.latest("stage", "REVISION") else "MANUSCRIPT_GENERATION"
    return campaign.ledger.get(campaign.ref(stage, "latex"))


def compile_pdf(tex):
    binary = os.environ.get("ASRH_TECTONIC") or shutil.which("tectonic")
    if not binary:
        raise ValueError("Install Tectonic or set ASRH_TECTONIC to its executable")
    with tempfile.TemporaryDirectory(prefix="asrh-tex-") as tmp:
        destination = Path(tmp)
        (destination / "manuscript.tex").write_bytes(tex)
        result = subprocess.run(
            [binary, "--only-cached", "--keep-logs", "--untrusted", "manuscript.tex"],
            cwd=tmp, capture_output=True, timeout=60, check=False)
        diagnostic = (destination / "manuscript.log")
        log = diagnostic.read_text(encoding="utf-8", errors="replace") if diagnostic.exists() else ""
        if result.returncode or "undefined references" in log.lower() or "undefined citation" in log.lower():
            raise ValueError("LaTeX compilation failed: " + result.stderr.decode(errors="replace")[-2000:])
        return (destination / "manuscript.pdf").read_bytes()


def research_package(campaign, destination):
    ledger = campaign.ledger
    campaign.audit()
    tex = manuscript(campaign)
    artifacts = {}
    events = ledger.events()
    for event in events:
        for key, ref in event["payload"].get("artifacts", {}).items():
            artifacts[f"checkpoints/{event['id']:04d}-{event['name']}/{key}"] = ref
    named = {
        "frozen-protocol.json": campaign.ref("PROTOCOL_FROZEN", "protocol"),
        "candidate.json": campaign.ref("CANDIDATE_FROZEN", "candidate"),
        "training.json": campaign.ref("DEVELOPMENT_EXPERIMENTS", "training"),
        "validation.json": campaign.ref("DEVELOPMENT_VALIDATION", "validation"),
        "confirmatory.json": campaign.ref("SEALED_EVALUATION", "final"),
        "confirmatory-config.json": campaign.ref("SEALED_EVALUATION", "sealed_request"),
        "analysis.json": campaign.ref("EVIDENCE_VERIFICATION", "analysis"),
        "claim.json": campaign.ref("EVIDENCE_VERIFICATION", "claim"),
        "reproduction.json": campaign.ref("INDEPENDENT_REPRODUCTION", "reproduction"),
        "figure.svg": campaign.ref("MANUSCRIPT_GENERATION", "figure"),
        "source/worker.py": campaign.ref("INITIALIZED", "source"),
    }
    for stage, artifact, path in (("INDEPENDENT_PEER_REVIEW", "reviews", "reviewers.json"),
                                  ("REVISION", "response", "response-to-reviewers.json")):
        if ledger.latest("stage", stage):
            named[path] = campaign.ref(stage, artifact)
    with ZipFile(destination, "w", ZIP_DEFLATED) as package:
        package.writestr("manuscript.tex", tex)
        final_environment = next(event["payload"]["environment"] for event in events
                                 if event["kind"] == "job_start" and event["payload"]["purpose"] == "final")
        flags = "-I" if final_environment["third_party"] else "-I -S"
        package.writestr("replay.txt", f"python {flags} source/worker.py < confirmatory-config.json\n"
                         "Match the Python build and dependencies recorded in environment.json.\n"
                         "Compare the result field against confirmatory.json using canonical sorted JSON.\n")
        package.writestr("environment.json", encode(final_environment))
        package.writestr("journal.json", encode(events))
        package.writestr("artifact-index.json", encode({**named, **artifacts}))
        for key in sorted(set(artifacts.values())):
            package.writestr("objects/" + key, ledger.get(key))
        for path, key in named.items():
            package.writestr(path, ledger.get(key))
        for source in Path(__file__).resolve().parent.glob("*"):
            if source.suffix in {".py", ".json"}:
                package.write(source, f"source/asrh/{source.name}")
        verifier = PROJECT / "scripts" / "verify_package.py"
        if verifier.is_file():
            package.write(verifier, "verify_package.py")


def parser():
    root = argparse.ArgumentParser(prog="asrh")
    root.add_argument("--workspace", type=Path, default=Path(".asrh"))
    cmds = root.add_subparsers(dest="command", required=True)
    for name in ("doctor", "status", "pause", "review", "revise", "terminate"):
        cmds.add_parser(name)
    for name in ("init", "plan", "run"):
        cmd = cmds.add_parser(name)
        cmd.add_argument("--config", type=Path, required=name != "init",
                         default=Path("configs/robotics.toml"))
        if name == "run":
            cmd.add_argument("--steps", type=int)
    cmds.add_parser("resume").add_argument("--steps", type=int)
    for name, actions in (("skills", ["list"]), ("tools", ["list"]), ("agents", ["list"]),
                          ("benchmark", ["list", "run"]), ("experiments", ["list"]),
                          ("evidence", ["audit"])):
        cmds.add_parser(name).add_argument("action", choices=actions)
    bibliography = cmds.add_parser("literature").add_subparsers(dest="action", required=True)
    search = bibliography.add_parser("search")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("--provider", choices=("crossref", "openalex", "both"), default="crossref")
    search.add_argument("--openalex-filter", help="OpenAlex filter expression")
    search.add_argument("--page", type=int, default=1, help="OpenAlex result page")
    bibliography.add_parser("resolve").add_argument("doi")
    bibliography.add_parser("list", help="List saved literature searches offline")
    bibliography.add_parser("show", help="Read a saved literature search offline").add_argument("digest")
    study = cmds.add_parser("study").add_subparsers(dest="action", required=True)
    study_record = study.add_parser("record", help="Freeze a protocol or record evidence, a claim, or a checkpoint")
    study_record.add_argument("file", type=Path)
    study_record.add_argument("--attachment", type=Path)
    study.add_parser("trace", help="Trace a study record and its evidence offline").add_argument("digest")
    study.add_parser("screen", help="Run the offline title-screening assistant").add_argument("search_digest")
    screening_approval = study.add_parser("approve-screening", help="Record an attested human screening review")
    screening_approval.add_argument("proposal")
    screening_approval.add_argument("review", type=Path)
    screening_approval.add_argument("--protocol", required=True)
    screening_approval.add_argument("--gate", required=True)
    screening_approval.add_argument("--signer", required=True)
    screening_approval.add_argument("--reason", required=True)
    screening_approval.add_argument("--outcome", choices=("pass", "fail"), required=True)
    screening_approval.add_argument("--attest", action="store_true", required=True)
    experiment = cmds.add_parser("experiment", help="Run and replay a frozen local experiment")
    local = experiment.add_subparsers(dest="action", required=True)
    local.add_parser("methods", help="List supported local methods and their raw row contracts")
    local.add_parser("freeze", help="Freeze a local experiment protocol").add_argument("file", type=Path)
    run_local = local.add_parser("run", help="Run a trusted Python worker on the frozen split")
    for flag in ("worker", "evaluation"):
        run_local.add_argument(f"--{flag}", type=Path, required=True)
    preparation = run_local.add_mutually_exclusive_group(required=True)
    preparation.add_argument("--train", type=Path)
    preparation.add_argument("--setup", type=Path)
    local.add_parser("replay", help="Replay a result from archived code and inputs").add_argument("event")
    local.add_parser("trace", help="Trace a result to the original model and predictions").add_argument("event")
    raw_local = local.add_parser("raw", help="Extract audited raw predictions byte for byte")
    raw_local.add_argument("event")
    raw_local.add_argument("--output", type=Path)
    from .library import KINDS

    library = cmds.add_parser("library", help="Share versioned local research resources").add_subparsers(
        dest="action", required=True
    )
    library.add_parser("init", help="Initialize a local resource catalog")
    library_add = library.add_parser("add", help="Archive resource metadata and an optional local file")
    library_add.add_argument("--kind", choices=KINDS, required=True)
    for option in ("title", "origin", "version", "license", "actor"):
        library_add.add_argument(f"--{option}", required=True)
    library_add.add_argument("--note", default="")
    library_add.add_argument("--file", type=Path)
    library_find = library.add_parser("find", help="Find resources by metadata offline")
    library_find.add_argument("query", nargs="?", default="")
    library_find.add_argument("--kind", choices=KINDS)
    library_find.add_argument("--limit", type=int, default=20)
    library_show = library.add_parser("show", help="Read a resource or one archived page")
    library_show.add_argument("event")
    library_show.add_argument("--page", type=int)
    library_use = library.add_parser("use", help="Copy a pinned resource into a research workspace")
    library_use.add_argument("event")
    library_use.add_argument("--target", type=Path, required=True)
    research = cmds.add_parser("research").add_subparsers(dest="action", required=True)
    reopen = research.add_parser("reopen", help="Read the current dossier and next step from the audited ledger")
    reopen.add_argument("--trace", action="store_true", help="Show the evidence behind the suggested next step")
    research_init = research.add_parser("init", help="Freeze an exploratory research brief")
    research_init.add_argument("topic")
    research_init.add_argument("--domain", choices=("general", "engineering", "simulation", "computer-science", "ai"),
                               default="general")
    research_init.add_argument("--constraints", required=True)
    research_init.add_argument("--idea", default="")
    collect = research.add_parser("collect", help="Search public metadata online and archive each response")
    collect.add_argument("--provider", choices=("crossref", "openalex", "both"), default="both")
    collect.add_argument("--limit", type=int, default=6)
    collect.add_argument("--datasets", action="store_true")
    collect.add_argument("--query", action="append", default=[], help="Record an exploratory follow-up query")
    collect_local = research.add_parser("collect-local", help="Search archived source notes and datasets offline")
    collect_local.add_argument("--query")
    collect_local.add_argument("--full-text", action="store_true", help="Search archived full-text pages as well")
    guide = research.add_parser("guide", help="Get local, evidence-linked academic guidance")
    guide.add_argument("intent", choices=("advise", "resources", "test", "simulate"))
    guide.add_argument("--query")
    guide.add_argument("--plan")
    guide.add_argument("--config", type=Path)
    simulate = research.add_parser("simulate", help="Run a registered virtual campaign from a preflight receipt")
    simulate.add_argument("preflight")
    simulate.add_argument("--target", type=Path, required=True)
    simulate.add_argument("--steps", type=int, default=6)
    collect_local.add_argument("--limit", type=int, default=10)
    attach = research.add_parser("attach", help="Archive a dataset or source note supplied by the operator")
    attach.add_argument("path", type=Path)
    attach.add_argument("--kind", choices=("source-note", "dataset"), required=True)
    attach.add_argument("--source", required=True)
    attach.add_argument("--note", required=True)
    prepare = research.add_parser("prepare", help="Record and export a bounded model request offline")
    prepare.add_argument("stage", choices=("ideate", "critique", "plan"))
    prepare.add_argument("--search", action="append", default=[])
    prepare.add_argument("--material", action="append", default=[])
    prepare.add_argument("--previous")
    prepare.add_argument("--candidate")
    prepare.add_argument("--dataset", action="append", default=[])
    submit = research.add_parser("submit", help="Validate and archive an externally prepared JSON response")
    submit.add_argument("request")
    submit.add_argument("file", type=Path)
    submit.add_argument("--actor", required=True)
    model = research.add_parser("run", help="Run an archived research request (local Ollama by default)")
    model.add_argument("request")
    model.add_argument("--model", required=True)
    explore = research.add_parser("explore", help="Run a bounded ideation and critique cycle")
    explore.add_argument("--model", required=True)
    explore.add_argument("--search", action="append", default=[])
    explore.add_argument("--material", action="append", default=[])
    explore.add_argument("--revise", action="store_true", help="Repeat the cycle once using the first critique")
    for command in (model, explore):
        command.add_argument("--backend", choices=("ollama", "openai"), default="ollama")
    check_content = research.add_parser("check-content", help="Check plan statements against attached source facts")
    check_content.add_argument("event")
    check_content.add_argument("manifest", type=Path)
    full_text = research.add_parser("add-full-text", help="Archive a PDF or UTF-8 full-text source")
    full_text.add_argument("path", type=Path)
    full_text.add_argument("--source", required=True)
    full_text.add_argument("--version", required=True)
    fetch_text = research.add_parser("fetch-full-text", help="Explicitly retrieve and archive a PDF over HTTPS")
    fetch_text.add_argument("url")
    fetch_text.add_argument("--version", required=True)
    show_text = research.add_parser("show-full-text", help="Read or search the archived source offline")
    show_text.add_argument("event")
    show_text.add_argument("--page", type=int)
    show_text.add_argument("--query")
    brief = research.add_parser("brief", help="Render a plan draft or a checked review copy")
    brief.add_argument("event")
    brief.add_argument("--for-review", action="store_true", help="Require the latest content check to pass")
    cmds.add_parser("verify").add_argument("--independent", action="store_true", required=True)
    export = cmds.add_parser("export")
    export.add_argument("--format", choices=["latex", "pdf", "research-package"], required=True)
    export.add_argument("--output", type=Path)
    approve = cmds.add_parser("approve")
    approve.add_argument("--signer", required=True)
    approve.add_argument("--attest", action="store_true", required=True,
                         help="Attest responsibility, authorship, disclosure and submission review")
    dashboard = cmds.add_parser("dashboard")
    dashboard.add_argument("--port", type=int, default=8765)
    return root


def literature_command(args):
    from .literature import archive_search, resolve, search_snapshot

    if args.action == "resolve":
        dump(resolve(args.doi))
        return

    ledger = Ledger(args.workspace, create=args.action == "search")
    try:
        if args.action == "search":
            snapshot = search_snapshot(args.query, args.limit, args.provider,
                                       openalex_filter=args.openalex_filter, page=args.page)
            receipt = archive_search(ledger, snapshot, args.provider)
            dump(receipt)
            if receipt["status"] != "complete":
                raise ValueError("One or more literature providers failed. Inspect the saved search by digest.")
            return

        ledger.audit()
        events = ledger.events("literature_search")
        if args.action == "list":
            dump([{"digest": event["digest"], "at": event["at"], "provider": event["name"],
                   "status": event["payload"]["status"]} for event in events])
            return
        event = next((event for event in events if event["digest"] == args.digest), None)
        if event is None:
            raise ValueError("No saved literature search with that digest")
        dump({"digest": event["digest"], "at": event["at"], "status": event["payload"]["status"],
              **ledger.json(event["payload"]["artifacts"]["snapshot"])})
    finally:
        ledger.close()


def research_command(args):
    from . import research

    ledger = Ledger(args.workspace, create=args.action == "init")
    try:
        if args.action == "init":
            output = research.init(ledger, args.topic, args.domain, args.constraints, args.idea)
        elif args.action == "reopen":
            from .dossier import reopen

            output = reopen(ledger, include_trace=args.trace)
        elif args.action == "collect":
            output = research.collect(ledger, provider=args.provider, limit=args.limit,
                                      datasets=args.datasets, queries=args.query)
            dump(output)
            if any(item["status"] != "complete" for item in output):
                raise ValueError("Some discovery providers failed. Archived responses remain available.")
            return
        elif args.action == "attach":
            output = research.attach(ledger, args.path, args.source, args.note, args.kind)
        elif args.action == "collect-local":
            output = research.collect_local(ledger, query=args.query, limit=args.limit, include_full_text=args.full_text)
        elif args.action == "guide":
            from .advisor import guide

            output = guide(ledger, args.intent, query=args.query, plan=args.plan, config=args.config)
        elif args.action == "simulate":
            from .advisor import simulate

            output = simulate(ledger, args.preflight, args.target, args.steps)
        elif args.action == "add-full-text":
            output = research.add_full_text(ledger, args.path, args.source, args.version)
        elif args.action == "fetch-full-text":
            output = research.fetch_full_text(ledger, args.url, args.version)
        elif args.action == "show-full-text":
            output = research.show_full_text(ledger, args.event, args.page, args.query)
        elif args.action == "prepare":
            output = research.prepare(ledger, args.stage, searches=args.search, materials=args.material,
                                      previous=args.previous, candidate=args.candidate, datasets=args.dataset)
        elif args.action == "submit":
            with args.file.open("rb") as file:
                data = file.read(1_000_001)
            if len(data) > 1_000_000:
                raise ValueError("Model input file exceeds the response size limit")
            output = research.submit(ledger, args.request, json.loads(data), args.actor)
        elif args.action == "brief":
            print(research.brief(ledger, args.event, for_review=args.for_review))
            return
        elif args.action == "check-content":
            manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
            output = research.check_content(ledger, args.event, manifest)
            dump(output)
            if output["status"] != "pass":
                raise ValueError("Plan held by source content check. See the archived findings.")
            return
        elif args.action == "explore":
            outputs = research.explore(ledger, args.model, searches=args.search, materials=args.material,
                                       revise=args.revise, backend=args.backend)
            dump(outputs)
            if outputs[-1]["status"] != "complete":
                raise ValueError("Exploration stopped at an archived unsuccessful role response.")
            return
        else:
            output = research.run(ledger, args.request, args.model, backend=args.backend)
        dump(output)
        if output.get("status") in ("failed", "rejected"):
            raise ValueError("Role response did not pass validation. Inspect the archived response.")
    finally:
        ledger.close()


def experiment_command(args):
    from .local_test import METHODS, execute, raw_result, settings, trace_result
    from .study import record

    if args.action == "methods":
        dump(METHODS)
        return
    ledger = Ledger(args.workspace, create=args.action == "freeze")
    try:
        if args.action == "freeze":
            protocol = json.loads(args.file.read_text(encoding="utf-8-sig"))
            if not isinstance(protocol, dict) or protocol.get("kind") != "protocol":
                raise ValueError("The freeze command expects a protocol JSON object")
            settings(protocol)
            output = record(ledger, protocol)
        elif args.action == "run":
            output = execute(ledger, paths={"worker": args.worker, "train": args.setup or args.train,
                                            "evaluation": args.evaluation}, setup=args.setup is not None)
        elif args.action == "replay":
            output = execute(ledger, original=args.event)
        elif args.action == "raw":
            raw = raw_result(ledger, args.event)
            if args.output is None:
                sys.stdout.buffer.write(raw)
            else:
                with args.output.open("xb") as stream:
                    stream.write(raw)
            return
        else:
            output = trace_result(ledger, args.event)
        dump(output)
        if args.action == "replay" and not output["byte_identical"]:
            raise ValueError("Replay differs from the original. Inspect the recorded replay event.")
    finally:
        ledger.close()


def library_command(args):
    from contextlib import closing

    from . import library

    with closing(Ledger(args.workspace, create=args.action == "init")) as ledger:
        if args.action == "init":
            output = library.init(ledger)
        elif args.action == "add":
            output = library.add(ledger, kind=args.kind, title=args.title, origin=args.origin,
                                 version=args.version, license=args.license, actor=args.actor,
                                 note=args.note, path=args.file)
        elif args.action == "find":
            output = library.find(ledger, args.query, kind=args.kind, limit=args.limit)
        elif args.action == "show":
            output = library.show(ledger, args.event, page=args.page)
        else:
            with closing(Ledger(args.target)) as target:
                output = library.use(ledger, target, args.event)
        dump(output)


def dispatch(args):
    name = args.command
    if name == "doctor":
        dump(health())
        return
    if name == "skills":
        dump([p.parent.name for p in sorted(SKILLS.glob("*/SKILL.md"))])
        return
    if name == "tools":
        dump([{"name": lab.name, "dependencies": lab.dependencies, "source": lab.source.name}
              for lab in TOOLS.values()])
        return
    if name == "agents":
        dump({"roles": ROLES, "provider": "offline"})
        return
    if name == "literature":
        literature_command(args)
        return
    if name == "research":
        research_command(args)
        return
    if name == "library":
        library_command(args)
        return
    if name == "experiment":
        experiment_command(args)
        return
    if name == "study":
        from .study import approve_screening, record, trace
        ledger = Ledger(args.workspace, create=args.action == "record")
        try:
            if args.action == "record":
                document = json.loads(args.file.read_text(encoding="utf-8-sig"))
                attachment = args.attachment.read_bytes() if args.attachment else None
                dump(record(ledger, document, attachment=attachment))
            elif args.action == "screen":
                from .screening import screen
                output = screen(ledger, args.search_digest)
                dump(output)
                if output["status"] != "complete":
                    raise ValueError("Screening failed. Inspect the archived proposal.")
            elif args.action == "approve-screening":
                review = json.loads(args.review.read_text(encoding="utf-8-sig"))
                dump(approve_screening(ledger, gate=args.gate, protocol=args.protocol, proposal=args.proposal,
                                       signer=args.signer, attested=args.attest, review=review,
                                       reason=args.reason, outcome=args.outcome))
            else:
                dump(trace(ledger, args.digest))
        finally:
            ledger.close()
        return
    if name == "benchmark":
        if args.action == "list":
            dump(BENCHMARKS)
        else:
            from .benchmark import run_benchmark
            dump(run_benchmark())
        return
    if name == "plan":
        config = load_config(args.config)
        dump({"config": config, "protocol": protocol_for(config["study"]),
              "stage_order": STAGES, "planned_jobs": 6})
        return
    if name in ("init", "run"):
        config = load_config(args.config)
        if config["execution"]["sandbox_required"]:
            raise ValueError("No verified sandbox runner is registered. Use trusted pilot mode explicitly.")
    if name == "dashboard":
        from .dashboard import serve
        serve(args.workspace, args.port)
        return
    ledger = Ledger(args.workspace, create=name in ("init", "run"))
    try:
        campaign = Campaign(ledger)
        if name == "pause":
            if ledger.state() in TERMINAL:
                raise ValueError("Terminal campaigns cannot be paused")
            ledger.append("control", "pause", {"paused": True})
            dump({"paused": True, "effect": "next stage boundary"})
        elif name == "status":
            dump(snapshot(campaign))
        elif name == "experiments":
            dump(snapshot(campaign)["experiments"])
        elif name == "evidence":
            audit = campaign.audit()
            audit.pop("analysis", None)
            dump(audit)
        elif name == "export":
            campaign.audit()
            path = args.output or Path({"latex": "manuscript.tex", "pdf": "manuscript.pdf",
                                       "research-package": "research-package.zip"}[args.format])
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                raise ValueError(f"Output already exists: {path}")
            if args.format == "research-package":
                try:
                    research_package(campaign, path)
                except Exception:
                    path.unlink(missing_ok=True)
                    raise
            else:
                tex = manuscript(campaign)
                path.write_bytes(tex if args.format == "latex" else compile_pdf(tex))
            dump({"output": str(path.resolve())})
        else:
            with ledger.writer():
                if name in ("init", "run"):
                    campaign.initialize(config)
                if name in ("run", "resume"):
                    if getattr(args, "steps", None) is not None and args.steps < 1:
                        raise ValueError("--steps must be positive")
                    state = campaign.run(limit=args.steps, unpause=name == "resume")
                    dump({"state": state})
                elif name == "verify":
                    campaign.audit()
                    key = campaign.reproduce(f"audit-replay-{len(ledger.events('verification')) + 1}")
                    result = ledger.json(key)
                    ledger.append("verification", "independent_replay", {"artifacts": {"verification": key}})
                    dump(result)
                    if not result["matched"]:
                        raise IntegrityError("Additional replay disagrees")
                elif name == "review":
                    if ledger.state() == "MANUSCRIPT_GENERATION":
                        campaign.run(limit=1)
                    dump(campaign.value("INDEPENDENT_PEER_REVIEW", "reviews"))
                elif name == "revise":
                    if ledger.state() == "INDEPENDENT_PEER_REVIEW":
                        campaign.run(limit=1)
                    dump(campaign.value("REVISION", "response"))
                elif name == "approve":
                    campaign.approve(args.signer, args.attest)
                    dump({"state": ledger.state()})
                elif name == "terminate":
                    campaign.termination("TERMINATED", "Operator ended campaign")
                    dump({"state": ledger.state()})
                else:
                    dump({"state": ledger.state()})
    finally:
        ledger.close()


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        dispatch(args)
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print(f"asrh: {exc}", file=sys.stderr)
        return 1
    return 0
