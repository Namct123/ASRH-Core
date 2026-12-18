"""Topic planning is deliberately separate from the experiment runtime."""
import argparse
import json
from pathlib import Path
import sqlite3

from .review import create, inspect_plan


def main(argv):
    parser = argparse.ArgumentParser(prog="asrh plan")
    parser.add_argument("action",choices=["challenge","create","explore","refine","reassess","show","verify","trace","approve","reject","export"])
    parser.add_argument("--project",required=True)
    parser.add_argument("--candidate", action="append")
    parser.add_argument("--nli", action="append", type=Path)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--priorities", type=Path)
    parser.add_argument("--workspace",type=Path,default=Path(".asrh/v2"))
    parser.add_argument("--from-project")
    parser.add_argument("--brief", type=Path)
    parser.add_argument("--objective", choices=["lower", "higher"])
    parser.add_argument("--replication")
    parser.add_argument("--topic")
    parser.add_argument("--full-text", type=Path, action="append")
    parser.add_argument("--model")
    parser.add_argument("--catalog",type=Path)
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--provider",choices=["local","both","crossref","openalex"],default="local")
    parser.add_argument("--limit",type=int,default=7)
    parser.add_argument("--cpu",type=int,default=80)
    parser.add_argument("--review-hash")
    parser.add_argument("--reviewer")
    parser.add_argument("--reason")
    args = parser.parse_args(argv)
    try:
        if args.action == "challenge":
            from .challenge import challenge
            if (args.topic or args.model or args.provider != "local" or args.catalog or args.profile
                    or args.from_project or args.brief or args.objective or args.replication):
                raise ValueError("Challenge reads --candidate plans and local --nli checkpoints")
            result = challenge(args.workspace, args.project, args.candidate, args.nli,
                               3 if args.rounds is None else args.rounds, args.priorities, args.full_text)
        elif args.nli or args.candidate or args.rounds is not None or args.priorities:
            raise ValueError("Use challenge with panel options")
        elif args.action == "refine":
            from .revision import refine
            if args.topic or args.provider != "local" or args.catalog or args.profile:
                raise ValueError("Use a prior plan or a local brief and sources")
            result = refine(args.workspace, args.project, args.from_project, args.brief, args.full_text,
                            args.objective, args.replication, args.model)
        elif args.brief or args.objective or args.replication:
            raise ValueError("Use refine for revision options")
        elif args.action == "reassess":
            from .deliberation import reassess
            if args.topic or args.full_text or args.model or args.provider != "local" or args.catalog or args.profile:
                raise ValueError("Reassessment uses only the recorded inputs")
            result = reassess(args.workspace, args.project, args.from_project)
        elif args.from_project:
            raise ValueError("Use reassess with --from-project")
        elif args.action == "explore":
            from .deliberation import explore
            if args.catalog or args.profile or args.provider != "local":
                raise ValueError("Explore uses local documents without profiles")
            result = explore(args.workspace, args.project, args.topic, args.full_text, args.model, args.cpu)
        elif args.full_text or args.model:
            raise ValueError("Use explore for local full texts and model")
        elif args.action == "create":
            result = create(args.workspace,args.project,args.topic,args.provider,args.limit,
                            args.catalog,args.profile,args.cpu)
        else:
            result = inspect_plan(args.workspace,args.project,args.action,args.review_hash,
                                  args.reviewer,args.reason)
        print(json.dumps(result,indent=2))
        return 2 if result.get("status") == "HOLD" else 0
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        parser.exit(1,f"plan: {exc}\n")
