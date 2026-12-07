"""Content-addressed evidence and append-only campaign journal."""

import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone


class IntegrityError(ValueError):
    pass


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Ledger:
    def __init__(self, root, create=False):
        self.root = Path(root).resolve()
        self.path = self.root / "ledger.sqlite3"
        if not create and not self.path.is_file():
            raise ValueError(f"No campaign at {self.root}")
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=10)
        self.db.row_factory = sqlite3.Row
        if create:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS journal (
                    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
                    payload TEXT NOT NULL, at TEXT NOT NULL,
                    previous TEXT NOT NULL, digest TEXT NOT NULL UNIQUE
                );
                CREATE TRIGGER IF NOT EXISTS journal_update BEFORE UPDATE ON journal
                BEGIN SELECT RAISE(ABORT, 'append-only journal'); END;
                CREATE TRIGGER IF NOT EXISTS journal_delete BEFORE DELETE ON journal
                BEGIN SELECT RAISE(ABORT, 'append-only journal'); END;
            """)

    def close(self):
        self.db.close()

    def put(self, data):
        key = digest(data)
        directory = self.root / "objects" / key[:2]
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / key
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as file:
                file.write(data)
                temp = Path(file.name)
            try:
                os.replace(temp, target)
            finally:
                temp.unlink(missing_ok=True)
        self.get(key)
        return key

    def get(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{64}", key):
            raise IntegrityError("Malformed artifact hash")
        path = self.root / "objects" / key[:2] / key
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise IntegrityError(f"Missing artifact {key}") from exc
        if digest(data) != key:
            raise IntegrityError(f"Hash mismatch for {key}")
        return data

    def object(self, value):
        return self.put(encode(value))

    def json(self, key):
        return json.loads(self.get(key))

    def append(self, kind, name, payload):
        at = datetime.now(timezone.utc).isoformat()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            head = self.db.execute("SELECT digest FROM journal ORDER BY id DESC LIMIT 1").fetchone()
            previous = head["digest"] if head else ""
            key = digest(encode([kind, name, payload, at, previous]))
            self.db.execute(
                "INSERT INTO journal(kind,name,payload,at,previous,digest) VALUES(?,?,?,?,?,?)",
                (kind, name, encode(payload).decode(), at, previous, key))
        return key

    def events(self, kind=None):
        query = "SELECT * FROM journal"
        args = ()
        if kind is not None:
            query += " WHERE kind=?"
            args = (kind,)
        return [{**dict(row), "payload": json.loads(row["payload"])}
                for row in self.db.execute(query + " ORDER BY id", args)]

    def latest(self, kind, name=None):
        return next((event["payload"] for event in reversed(self.events(kind))
                     if name is None or event["name"] == name), None)

    def state(self):
        events = self.events("stage")
        return events[-1]["name"] if events else None

    def audit(self, *, events=None):
        events = self.events() if events is None else events
        previous = ""
        count = 0
        for event in events:
            kind, name, payload, at, link, key = (
                event[k] for k in ("kind", "name", "payload", "at", "previous", "digest"))
            if link != previous or key != digest(encode([kind, name, payload, at, link])):
                raise IntegrityError(f"Journal chain mismatch at event {event['id']}")
            for artifact in payload.get("artifacts", {}).values():
                self.get(artifact)
                count += 1
            previous = key
        result = {"artifact_references": count, "journal_head": previous}
        if any(event["kind"] == "study_record" for event in events):
            from .study import audit_records
            (protocol_digest, version), observed, counts, workflow = audit_records(self, events)
            result["study_records"] = {**counts, "current_protocol": protocol_digest, "version": version,
                                       "observations_recorded": observed}
            if workflow["gates"]:
                result["study_records"]["workflow"] = workflow
        return result

    def writer(self):
        return writer_lock(self.root)


@contextmanager
def writer_lock(root):
    """Serialize writers with an OS-released advisory file lock."""
    with (root / "writer.lock").open("a+b") as file:
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise ValueError("Another campaign writer is active") from exc
        else:
            import fcntl
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("Another campaign writer is active") from exc
        yield
