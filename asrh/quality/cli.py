"""Local quality runs with archived votes and deterministic rescoring."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import platform

from ..ledger import Ledger, digest, encode
from ..planning import claims, nli, panel
from ..planning.review import save
from ..v2.experiment import require
from ..v2.store import location
from . import reviewer, scoring
from .fixtures import scenarios


def root_for(workspace, project):
    root = location(workspace, project).parent.parent / "quality-v1" / project
    require(root.resolve() == root, "Benchmark links prohibited")
    return root


def fingerprint(module):
    return digest(Path(module.__file__).read_text(encoding="utf-8").encode())


def source(engine):
    modules = [reviewer, claims] + ([panel, nli] if engine == "panel" else [])
    return {m.__name__: fingerprint(m) for m in modules}


def protocol(split, cases):
    return dict(version=1, split=split, fixtures=digest(encode(cases)), scoring=fingerprint(scoring))


def result(manifest, cases, receipts):
    return dict(**manifest, receipts=digest(encode(receipts)), **scoring.report(cases, receipts))


def run(root, engine, split, folders=()):
    require(engine in ("claims", "panel") and bool(folders) == (engine == "panel"),
            "Supply local --nli checkpoints only for panel")
    cases = scenarios(split)
    models = [nli.Classifier(folder) for folder in folders]
    info = [m.info for m in models]
    if info:
        nli.validate_panel(info)
    candidate = dict(engine=engine, models=info, source=source(engine), python=platform.python_version())
    manifest = dict(candidate=candidate, protocol=protocol(split, cases))
    inputs = {c["id"]: c["packet"] for c in cases}
    root.mkdir(parents=True, exist_ok=False)
    with closing(Ledger(root, create=True)) as ledger:
        parent = save(ledger, "quality", "freeze", manifest, "")
        parent = save(ledger, "quality", "inputs", inputs, parent)
        receipts = {}
        for key, packet in inputs.items():
            receipts[key] = reviewer.review(packet, info, models)
            parent = save(ledger, "quality", key, receipts[key], parent)
        parent = save(ledger, "quality", "references", cases, parent)
        report = result(manifest, cases, receipts)
        save(ledger, "quality", "report", report, parent)
        (root / "report.json").write_bytes(encode(report))
    return verify(root)


def verify(root):
    with closing(Ledger(root)) as ledger:
        audit = ledger.audit()
        events = ledger.events()
        require(len(events) >= 5, "Incomplete run")
        manifest = ledger.json(events[0]["payload"]["artifacts"]["data"])
        cases = scenarios(manifest["protocol"]["split"])
        require(manifest["protocol"] == protocol(manifest["protocol"]["split"], cases),
                "Use the original benchmark and scoring version")
        inputs = {c["id"]: c["packet"] for c in cases}
        names = ["freeze", "inputs", *inputs, "references", "report"]
        require([e["name"] for e in events] == names, "Unexpected or incomplete journal")
        data = {}
        for event in events:
            payload = event["payload"]
            require(event["kind"] == "quality" and payload["parent"] == event["previous"], "Broken parent")
            data[event["name"]] = ledger.json(payload["artifacts"]["data"])
        require(data["references"] == cases and data["inputs"] == inputs, "Invalid benchmark inputs")
        candidate = manifest["candidate"]
        engine, info = candidate["engine"], candidate["models"]
        require(engine in ("claims", "panel") and bool(info) == (engine == "panel"), "Invalid engine")
        if info:
            nli.validate_panel(info)
        replay = candidate["source"] == source(engine)
        receipts = {key: data[key] for key in inputs}
        if replay:
            for key, packet in inputs.items():
                saved = receipts[key]
                require(saved == reviewer.review(packet, info, recorded=saved["pairs"]), "Replay mismatch")
        report = result(manifest, cases, receipts)
        require(encode(report) == encode(data["report"]) == (root / "report.json").read_bytes(),
                "Report mismatch")
        return dict(**report, audit=audit, decision_replay=replay)


def main(argv):
    parser = argparse.ArgumentParser(prog="asrh quality")
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("run", "verify", "compare"):
        p = sub.add_parser(cmd)
        p.add_argument("--workspace", type=Path, default=Path(".asrh/v2"))
        p.add_argument("--project", required=True)
        if cmd == "run":
            p.add_argument("--engine", required=True, choices=("claims", "panel"))
            p.add_argument("--split", required=True, choices=("development", "evaluation"))
            p.add_argument("--nli", type=Path, action="append", default=[])
        if cmd == "compare":
            p.add_argument("--baseline", required=True)
    args = parser.parse_args(argv)
    try:
        root = root_for(args.workspace, args.project)
        if args.command == "compare":
            base = verify(root_for(args.workspace, args.baseline))
            report = verify(root)
            output = scoring.compare(base, report)
            output["decision_replay"] = [base["decision_replay"], report["decision_replay"]]
            output["journals"] = [base["audit"], report["audit"]]
        else:
            report = (run(root, args.engine, args.split, args.nli) if args.command == "run"
                      else verify(root))
            output = {k: v for k, v in report.items() if k not in ("cases", "group", "kind", "domain")}
        print(json.dumps(output, indent=2))
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    return 0
