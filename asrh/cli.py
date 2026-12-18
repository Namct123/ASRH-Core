"""Command line for the ASRH core."""

import argparse
import json
import sys

from .agent_evaluation import benchmark, review
from .authenticated import subscription_status
from .campaign import freeze, run, status
from .literature import resolve, search


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        command = argv[0]
        if command == "plan" or argv[:2] == ["v2", "plan"]:
            from .planning.cli import main as plan_main
            return plan_main(argv[1:] if command == "plan" else argv[2:])
        if command == 'quality':
            from .quality.cli import main as quality_main
            return quality_main(argv[1:])
        if command == "v2":
            from .v2.cli import main as v2_main
            return v2_main(argv[1:])
        if (command in {"workflow", "research", "experiment", "study", "evidence", "literature", "library", "--workspace"}
                or command.startswith("--workspace=")):
            from .workflows.cli import main as workflow_main

            return workflow_main(argv[1:] if command == "workflow" else argv)

    parser = argparse.ArgumentParser(prog="asrh")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="Draft a research protocol for human review")
    commands.add_parser('quality', help='Benchmark claim review and compare local runs')
    commands.add_parser("v2", help="Local persistent research runtime")
    commands.add_parser("workflow", help="Open the local-first research and simulation command groups")
    prepare = commands.add_parser("freeze", help="Freeze a development protocol, worker and input")
    for name in ("directory", "protocol", "worker", "input"):
        prepare.add_argument(name)
    for name in ("run", "status", "dashboard"):
        command = commands.add_parser(name)
        command.add_argument("directory")
        if name == "dashboard":
            command.add_argument("--port", type=int, default=8765)
    commands.add_parser("auth-status", help="Check local Codex CLI authentication")
    for name in ("agent-review", "agent-benchmark"):
        command = commands.add_parser(name)
        if name == "agent-review":
            command.add_argument("packet")
        command.add_argument("output")
        command.add_argument("--model", required=True)
        command.add_argument("--timeout", type=int, default=90)
    lookup = commands.add_parser("literature-search", help="Search Crossref over the network")
    lookup.add_argument("query")
    lookup.add_argument("--limit", type=int, default=10)
    commands.add_parser("literature-resolve", help="Resolve a DOI over the network").add_argument("doi")
    args = parser.parse_args(argv)
    try:
        match args.command:
            case "freeze":
                data = freeze(args.directory, args.protocol, args.worker, args.input)
            case "run":
                data = run(args.directory)
            case "status":
                data = status(args.directory)
            case "dashboard":
                from .dashboard import serve
                serve(args.directory, args.port)
                return 0
            case "auth-status":
                data = {"authentication": subscription_status()}
            case "agent-review":
                data = review(args.packet, args.output, model=args.model, timeout=args.timeout)
            case "agent-benchmark":
                data = benchmark(args.output, model=args.model, timeout=args.timeout)
            case "literature-search":
                data = search(args.query, args.limit)
            case "literature-resolve":
                data = resolve(args.doi)
        print(json.dumps(data, ensure_ascii=True, indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.exit(1, f"asrh: {error}\n")
    return 0
