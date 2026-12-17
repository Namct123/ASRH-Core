"""Bounded development runs with fresh-workspace replay."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

from ..ledger import encode, digest
from .assurance import analyze
from .queue import Queue, simulate


def launch(root, project, p, interrupt, source=None, trusted=False, domain="computational"):
    if p.get("schema") == 2 and (not trusted or not source or interrupt):
        raise ValueError("Use experiment run with --worker and --trusted-python")
    with closing(Queue(root, project, True)) as q:
        if q.register(p,domain,source=source)["status"] != "PASS":
            raise ValueError("Protocol on HOLD")
        q.move("PROTOCOL_LOCKED")
        q.move("DEVELOPMENT")
        if interrupt:
            a = q.claim()
            q.checkpoint(a, simulate(a.request, True))
            q.submit(a, failure="interrupted")
    with closing(Queue(root, project)) as q:
        q.trusted_python = trusted
        q.drain()
        if q.events("failure") and not all(j["status"] == "COMPLETED" for j in q.jobs()):
            raise ValueError("Incomplete run: " + q.last("failure")["payload"]["reason"])
        decision = analyze(q)
        return dict(analysis=q.last("metrics")["payload"]["artifacts"]["metrics"] if source else None,
                    raw=[j["result"] for j in q.jobs()], decision=decision["name"],
                    protocol=q.last("project")["payload"]["artifacts"]["protocol"])


def package(q):
    q.verify()
    p = q.frozen()
    data = dict(protocol=p, environment=q.json(q.last("project")["payload"]["artifacts"]["environment"]),
                raw=[j["result"] for j in q.jobs()], decision=q.last("decision")["name"])
    if p["schema"] == 2:
        data["source"] = q.last("project")["payload"]["artifacts"]["worker_source"]
        data["analysis"] = q.last("metrics")["payload"]["artifacts"]["metrics"]
    path = q.root / "reproduction.zip"
    with ZipFile(path, "x") as z:
        z.writestr("manifest.json", encode(data))
        if "source" in data:
            z.writestr("experiment.py",q.get(data["source"]))
        for f in Path(__file__).parent.glob("*.py"):
            z.write(f, "asrh/v2/"+f.name)
        for name in ("ledger.py","lab.py","__init__.py"):
            z.write(Path(__file__).parents[1]/name, "asrh/"+name)
        z.writestr("replay.py", "import sys\nfrom asrh.v2.demo import replay\n"
                   "r=replay('manifest.json', '--trusted-python' in sys.argv)\nprint(r)\n"
                   "sys.exit(0 if r['matched'] else 1)\n")
    return path


def replay(manifest, trusted=False, source=None):
    from .store import environment
    data = json.loads(Path(manifest).read_bytes())
    if environment() != data["environment"]:
        raise ValueError("Environment mismatch")
    if data["protocol"]["schema"] == 2:
        if not trusted:
            raise ValueError("Review experiment.py and use --trusted-python")
        if source is None:
            source = Path(manifest).with_name("experiment.py").read_bytes()
        if digest(source) != data["source"]:
            raise ValueError("Frozen source mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        actual = launch(tmp, "replay", data["protocol"], False, source, trusted)
        return dict(matched=actual["raw"] == data["raw"] and actual["decision"] == data["decision"]
                    and actual["analysis"] == data.get("analysis"),
                    actual=actual, limitation="same source, same environment")


def demo(root, project, path, source=None, trusted=False, domain="computational"):
    from .experiment import strict_json
    p = strict_json(Path(path).read_bytes())
    if not isinstance(p,dict):
        raise ValueError("Protocol must be an object")
    if source is not None and p.get("schema") != 2:
        raise ValueError("experiment run requires schema 2")
    launch(root, project, p, source is None, source, trusted, domain)
    with closing(Queue(root, project)) as q:
        zpath = package(q)
        with ZipFile(zpath) as z:
            manifest = q.root / "manifest.json"
            manifest.write_bytes(z.read("manifest.json"))
        try:
            result = replay(manifest, trusted, source)
        except (ValueError, OSError, KeyError) as exc:
            result = dict(matched=False, failure=type(exc).__name__)
        if source and result["matched"]:
            result["statistics"] = q.json(result["actual"]["analysis"])
        (q.root / "reproduction.json").write_bytes(encode(result))
        with q.transaction():
            q.record("replay", "MATCH" if result["matched"] else "REPRODUCTION_FAILED",
                     {"package":q.put(zpath.read_bytes()), "receipt":q.object(result)},
                     [q.last("decision")["digest"]])
        if not result["matched"]:
            raise ValueError("REPRODUCTION_FAILED")
        return result
