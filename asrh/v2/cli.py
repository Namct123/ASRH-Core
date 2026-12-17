"""Namespace deliberately separate from both historical command trees."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess

from .assurance import analyze
from .experiment import strict_json, check_source
from .extensions import advise, skills, plugins
from .demo import demo, package
from .protocol import DOMAINS, preflight
from .queue import Queue
from .report import build
from .store import location
from .stress import benchmark
from .view import server, snapshot

COMMANDS = {"project":"create list status export pause resume archive", "workflow":"inspect explain pause resume start",
            "protocol":"validate preflight lock", "jobs":"list status", "worker":"start status",
            "recovery":"inspect resume", "evidence":"verify trace", "budget":"status",
            "agents":"list advise", "plugins":"list", "skills":"list", "benchmark":"run", "report":"build", "analysis":"run", "reproduction":"export",
            "experiment":"run", "demo":"", "dashboard":"", "version":"", "doctor":""}


def dispatch(a):
    group, action = a.group, a.action
    root, project = a.workspace, a.project
    path = location(root, project)
    if a.dry_run:
        info = dict(destination=str(path), exists=path.exists(), schema=1, command=[group,action])
        if path.exists():
            uri = (path/"ledger.sqlite3").as_uri()+"?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                info["existing_schema"] = db.execute("PRAGMA user_version").fetchone()[0]
        return info
    if group in ("doctor","version"):
        return dict(runtime="2.0-dev", python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                    tectonic=bool(shutil.which("tectonic")), evaluation="LIVE_ISOLATION_UNVERIFIED")
    if group == "skills":
        return skills()
    if group == "plugins":
        return plugins()
    if group == "agents" and action == "list":
        from .extensions import ROLES
        return ROLES
    if group == "project" and action == "list":
        return sorted(f.parent.name for f in path.parent.glob("*/v2"))
    if group == "protocol" and action != "lock":
        protocol = strict_json(a.file.read_bytes())
        report = preflight(protocol)
        if a.worker and protocol.get("schema") == 2:
            check_source(a.worker.read_bytes())
        return report
    if group in ("demo","experiment"):
        source = None
        if group == "experiment":
            if not a.worker or not a.trusted_python:
                raise ValueError("Review worker and supply --worker PATH --trusted-python")
            source = a.worker.read_bytes()
            check_source(source)
        result = demo(root, project, a.file, source, a.trusted_python, a.domain)
        with closing(Queue(root,project)) as q:
            return dict(result, report=build(q))
    if group == "benchmark":
        return benchmark(root,project)
    if group == "dashboard":
        with server(root,project,a.port) as http:
            print(f"http://127.0.0.1:{http.server_port}",flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
            return {}
    create = group == "project" and action == "create"
    if create:
        data = strict_json(a.file.read_bytes())
        source = a.worker.read_bytes() if a.worker else None
        if not isinstance(data,dict):
            raise ValueError("Protocol must be an object")
        if data.get("schema") == 2:
            check_source(source)
    with closing(Queue(root, project, create)) as q:
        if create:
            return q.register(data, a.domain, source=source)
        q.trusted_python = a.trusted_python
        if group == "agents":
            return advise(q)
        if group == "evidence":
            return q.trace(a.event) if action == "trace" else q.verify()
        if group == "report":
            return build(q)
        if group == "reproduction":
            return str(package(q))
        if group == "analysis":
            decision = analyze(q)
            if q.frozen()["schema"] == 2:
                return dict(decision, statistics=q.json(q.last("metrics")["payload"]["artifacts"]["metrics"]))
            return decision
        if group == "project" and action == "export":
            q.verify()
            return q.events()
        if group == "recovery" and action == "resume":
            q.resume(a.limit)
        elif group == "worker" and action == "start":
            q.drain(a.limit)
        elif action in ("pause","archive","lock","start","resume"):
            if action == "resume" and q.stage != "PAUSED":
                raise ValueError("Only paused workflows resume here")
            target = {"pause":"PAUSED","archive":"ARCHIVED","lock":"PROTOCOL_LOCKED","start":"DEVELOPMENT"}
            q.move(target.get(action, q.last("stage")["payload"].get("source")))
        return snapshot(q)


def main(argv):
    parser = argparse.ArgumentParser(prog="asrh v2")
    parser.add_argument("group", choices=COMMANDS)
    parser.add_argument("action", nargs="?", default="")
    parser.add_argument("--workspace", type=Path, default=Path(".asrh/v2"))
    parser.add_argument("--project", default="spring")
    parser.add_argument("--domain", choices=DOMAINS, default="computational")
    parser.add_argument("--file", type=Path, default=Path("examples/v2/oscillator.json"))
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--worker", type=Path, help="Freeze a trusted single-file Python worker")
    parser.add_argument("--trusted-python", action="store_true", help="Allow execution of the reviewed frozen Python worker")
    parser.add_argument("--event")
    parser.add_argument("--limit",type=int,default=512)
    parser.add_argument("--port",type=int,default=8766)
    a = parser.parse_args(argv)
    if a.action not in COMMANDS[a.group].split(" "):
        parser.error(f"choose from {COMMANDS[a.group]}")
    try:
        result = dispatch(a)
        print(json.dumps(result, indent=2, allow_nan=False))
        if isinstance(result,dict):
            if result.get("preflight_report.json",result).get("status") == "PROTOCOL_UNSATISFIABLE":
                return 2
            if result.get("report",result).get("pdf") == "FAILED":
                return 1
    except (ValueError, OSError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"v2: {error}\n")
    return 0
