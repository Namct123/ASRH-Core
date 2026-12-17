"""One WAL and one object namespace per local project."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import platform
import re
import uuid

from ..ledger import Ledger, digest, encode
from .protocol import constitution, policy, preflight

STAGES = "DRAFT RESEARCH_QUESTION LITERATURE_REVIEW HYPOTHESIS PROTOCOL_DESIGN PREFLIGHT PROTOCOL_LOCKED DEVELOPMENT DEVELOPMENT_REVIEW VALIDATION CANDIDATE_FROZEN HUMAN_APPROVAL SEALED_EVALUATION INDEPENDENT_REVIEW REPRODUCTION SCIENTIFIC_DECISION MANUSCRIPT PUBLICATION_READY".split()
NEXT = dict(zip(STAGES, STAGES[1:]))


def uid():
    return uuid.uuid4().hex


def location(workspace, project):
    if not re.fullmatch("[a-z][a-z0-9_-]{0,47}", project):
        raise ValueError("Invalid project id")
    base = Path(workspace).resolve() / "projects-v2"
    root = base / project
    if root.resolve() != root or base.resolve() != base:
        raise ValueError("Project links prohibited")
    return root


def environment():
    return dict(python=platform.python_version(), platform=platform.platform(),
                code={x.name: digest(x.read_bytes()) for x in [
                    *Path(__file__).parent.glob("*.py"), Path(__file__).parents[1]/"lab.py",
                    Path(__file__).parents[1]/"ledger.py"]})


class Project(Ledger):
    def __init__(self, workspace, project, create=False):
        self.project = project
        root = location(workspace, project)
        if create:
            root.mkdir(parents=True, exist_ok=False)
        elif not (root / "v2").is_file():
            raise ValueError("Not a v2 project")
        super().__init__(root, create)
        self.sql = self.db.execute
        if create:
            self.sql("PRAGMA journal_mode=WAL")
            self.db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE jobs(id INTEGER PRIMARY KEY, seed INTEGER UNIQUE, status TEXT,
                    attempt TEXT UNIQUE, owner TEXT, expires REAL, deadline REAL,
                    tries INTEGER DEFAULT 0, checkpoint TEXT, result TEXT);
                CREATE TABLE used(ticket TEXT PRIMARY KEY);
                PRAGMA user_version=1;
                COMMIT;
            """)
            (root / "v2").touch(exist_ok=False)
        elif self.sql("PRAGMA user_version").fetchone()[0] != 1:
            self.close()
            raise ValueError("Unsupported schema")

    @contextmanager
    def transaction(self):
        with self.db:
            self.sql("BEGIN IMMEDIATE")
            yield

    def record(self, kind, name, refs=None, parents=(), **fields):
        if not self.db.in_transaction:
            raise RuntimeError("transaction required")
        at = datetime.now(timezone.utc).isoformat()
        row = self.sql("SELECT digest FROM journal ORDER BY id DESC LIMIT 1").fetchone()
        prev = row[0] if row else ""
        payload = dict(schema=1, project=self.project, actor="local-controller", artifacts=refs or {},
                       parents=list(parents), **fields)
        key = digest(encode([kind, name, payload, at, prev]))
        self.sql("INSERT INTO journal(kind,name,payload,at,previous,digest) VALUES(?,?,?,?,?,?)",
                 (kind, name, encode(payload).decode(), at, prev, key))
        return key

    def last(self, kind):
        import json
        row = self.sql("SELECT * FROM journal WHERE kind=? ORDER BY id DESC LIMIT 1", (kind,)).fetchone()
        if not row:
            raise ValueError("Missing " + kind)
        return dict(dict(row), payload=json.loads(row["payload"]))

    @property
    def stage(self):
        return self.last("stage")["name"]

    def register(self, p, domain="computational", owner="local", *, source=None):
        if self.events():
            raise ValueError("Immutable registration")
        reports = preflight(p)
        report = reports["preflight_report.json"]
        if report["status"] == "PASS" and p["schema"] == 2:
            from .experiment import check_source
            check_source(source)
        with self.transaction():
            if self.events():
                raise ValueError("Immutable registration")
            refs = {name: self.put(data.encode() if isinstance(data,str) else encode(data))
                    for name,data in reports.items()}
            for name in reports:
                (self.root/name).write_bytes(self.get(refs[name]))
            refs["protocol"] = self.object(p)
            refs["environment"] = self.object(environment())
            valid = report["status"] == "PASS"
            if valid:
                if p["schema"] == 2:
                    refs["worker_source"] = self.put(source)
                refs["constitution"] = self.object(constitution(p, domain))
                refs["profile"] = self.object(dict(project_id=self.project, name=self.project, owner=owner,
                    description="Synthetic development" if p["synthetic"] else "Local development",research_question=p["question"],research_domain=domain,
                    objectives=[p["criterion"]],hypotheses=[p["hypothesis"]],primary_metrics=list(p["metrics"])[:1],
                    secondary_metrics=list(p["metrics"])[1:],constraints=["virtual","offline"] if p["synthetic"] else ["development","offline"],budget=p["budget"],
                    protocol_version=refs["protocol"],code_version=refs["environment"],evidence_root=self.project))
            origin = self.record("project", self.project, refs, domain=domain, owner=owner,
                                 preflight=report["status"])
            self.record("stage", "PREFLIGHT" if valid else "HOLD", parents=[origin],
                        reason="synthetic protocol import", transition_id=uid(), policy=report["status"])
        return report

    def frozen(self):
        meta = self.last("project")["payload"]
        refs = meta["artifacts"]
        if meta["project"] != self.project or self.json(refs["environment"]) != environment():
            raise ValueError("Project/code/environment mismatch")
        p = self.json(refs["protocol"])
        if p["schema"] == 2:
            self.get(refs["worker_source"])
        if self.json(refs["constitution"]) != constitution(p, meta["domain"]):
            raise ValueError("Constitution mismatch")
        return p

    def move(self, target, reason="operator"):
        with self.transaction():
            self.verify()
            prior = self.last("stage")
            old = prior["name"]
            allowed = {"PAUSED", "ARCHIVED"} if old not in ("ARCHIVED", "PAUSED") else set()
            if old == "PAUSED":
                allowed.add(prior["payload"]["source"])
            if old in ("PREFLIGHT", "PROTOCOL_LOCKED"):
                allowed.add(NEXT[old])
            if target not in allowed:
                raise ValueError("DENY transition")
            if old == "PREFLIGHT" and target == "PROTOCOL_LOCKED":
                p = self.frozen()
                if policy("lock", old) != "ALLOW" or preflight(p)["preflight_report.json"]["status"] != "PASS":
                    raise ValueError("HOLD")
            if old == "PROTOCOL_LOCKED" and target == "DEVELOPMENT":
                p = self.frozen()

                self.db.executemany("INSERT INTO jobs(id,seed,status) VALUES(?,?,'QUEUED')",
                                    enumerate(c["seed"] for c in p["cases"]))
            if target == "ARCHIVED":
                self.sql("UPDATE jobs SET status='CANCELLED' WHERE status NOT IN ('COMPLETED','FAILED')")
            self.transition(target, reason)

    def transition(self, target, reason):
        prior = self.last("stage")
        return self.record("stage", target, parents=[prior["digest"]], source=prior["name"],
                           transition_id=uid(), reason=reason, policy="ALLOW", approval=None,
                           protocol_hash=self.last("project")["payload"]["artifacts"]["protocol"])

    def verify(self):
        receipt = self.audit()
        seen = set()
        for e in self.events():
            p = e["payload"]
            if p["project"] != self.project or not set(p["parents"]) <= seen or (seen and not p["parents"]):
                raise ValueError("Invalid provenance")
            seen.add(e["digest"])
        if not seen:
            raise ValueError("Empty project")
        return dict(receipt, schema=1)

    def trace(self, key):
        self.verify()
        events = {e["digest"]: e for e in self.events()}
        pending, result = [key], {}
        while pending:
            item = pending.pop()
            if item not in result:
                result[item] = events[item]
                pending.extend(events[item]["payload"]["parents"])
        return result
