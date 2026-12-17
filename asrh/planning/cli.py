"""Topic planning is deliberately separate from the experiment runtime."""
import argparse
import json
from pathlib import Path
import sqlite3

from .review import create, inspect_plan


def main(argv):
    parser = argparse.ArgumentParser(prog="asrh plan")
    parser.add_argument("action",choices=["create","show","verify","trace","approve","reject","export"])
    parser.add_argument("--project",required=True)
    parser.add_argument("--workspace",type=Path,default=Path(".asrh/v2"))
    parser.add_argument("--topic")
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
        if args.action == "create":
            result = create(args.workspace,args.project,args.topic,args.provider,args.limit,
                            args.catalog,args.profile,args.cpu)
        else:
            result = inspect_plan(args.workspace,args.project,args.action,args.review_hash,
                                  args.reviewer,args.reason)
        print(json.dumps(result,indent=2))
        return 2 if result.get("status") == "HOLD" else 0
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        parser.exit(1,f"plan: {exc}\n")
