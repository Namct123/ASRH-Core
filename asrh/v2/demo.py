"""Bounded synthetic cycle with a forced checkpoint interruption and fresh replay."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

from ..ledger import encode
from .assurance import analyze
from .queue import Queue, simulate


def launch(root, project, p, interrupt):
    with closing(Queue(root, project, True)) as q:
        if q.register(p)["status"] != "PASS":
            raise ValueError("Protocol on HOLD")
        q.move("PROTOCOL_LOCKED")
        q.move("DEVELOPMENT")
        if interrupt:
            a = q.claim()
            q.checkpoint(a, simulate(a.request, True))
            q.submit(a, failure="interrupted")
    with closing(Queue(root, project)) as q:
        q.drain()
        decision = analyze(q)
        return dict(raw=[j["result"] for j in q.jobs()], decision=decision["name"],
                    protocol=q.last("project")["payload"]["artifacts"]["protocol"])


def package(q):
    q.verify()
    p = q.frozen()
    data = dict(protocol=p, environment=q.json(q.last("project")["payload"]["artifacts"]["environment"]),
                raw=[j["result"] for j in q.jobs()], decision=q.last("decision")["name"])
    path = q.root / "reproduction.zip"
    with ZipFile(path, "x") as z:
        z.writestr("manifest.json", encode(data))
        for f in Path(__file__).parent.glob("*.py"):
            z.write(f, "asrh/v2/"+f.name)
        for name in ("ledger.py","lab.py","__init__.py"):
            z.write(Path(__file__).parents[1]/name, "asrh/"+name)
        z.writestr("replay.py", "from asrh.v2.demo import replay\nprint(replay('manifest.json'))\n")
    return path


def replay(manifest):
    from .store import environment
    data = json.loads(Path(manifest).read_bytes())
    if environment() != data["environment"]:
        raise ValueError("Environment mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        actual = launch(tmp, "replay", data["protocol"], False)
        return dict(matched=actual["raw"] == data["raw"] and actual["decision"] == data["decision"],
                    actual=actual, limitation="same source, same environment")


def demo(root, project, path):
    p = json.loads(Path(path).read_bytes())
    launch(root, project, p, True)
    with closing(Queue(root, project)) as q:
        zpath = package(q)
        with ZipFile(zpath) as z:
            manifest = q.root / "manifest.json"
            manifest.write_bytes(z.read("manifest.json"))
        result = replay(manifest)
        (q.root / "reproduction.json").write_bytes(encode(result))
        with q.transaction():
            q.record("replay", "MATCH" if result["matched"] else "REPRODUCTION_FAILED",
                     {"package":q.put(zpath.read_bytes()), "receipt":q.object(result)},
                     [q.last("decision")["digest"]])
        if not result["matched"]:
            raise ValueError("REPRODUCTION_FAILED")
        return result
