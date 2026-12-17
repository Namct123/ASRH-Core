"""Transactional reservations. Only the holder of a live attempt can commit."""
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from .experiment import strict_json, valid_output
import time

from .monitor import supervise
from ..ledger import encode
from .protocol import policy
from .store import Project, uid
from .worker import arm, simulate


@dataclass(frozen=True)
class Attempt:
    job: int
    attempt: str
    owner: str
    request: dict
    receipt: str


def inputs(p, i):
    case = p["cases"][i]
    if p["schema"] == 2:
        return dict(case)
    req = dict(worker=p["worker"], seed=case["seed"])
    if p["worker"] == "oscillator":
        req.update(c=case["c"], steps=p["steps"], dt=p["duration"]/p["steps"])
    return req


class Queue(Project):
    clock = staticmethod(time.time)
    trusted_python = False

    def jobs(self):
        return [dict(r) for r in self.sql("SELECT * FROM jobs ORDER BY id")]

    def verify(self):
        if not self.db.in_transaction:
            with self.transaction():
                return self.verify()
        receipt = super().verify()
        jobs = self.jobs()
        p = self.json(self.last("project")["payload"]["artifacts"]["protocol"])
        started = any(e["name"]=="DEVELOPMENT" for e in self.events("stage"))
        if len(jobs) != (len(p["cases"]) if started else 0):
            raise ValueError("Queue length mismatch")
        reservations, results = {}, {}
        prepared = {}
        for e in self.events("result_ready"):
            job = e["payload"]["job"]
            if job in prepared:
                raise ValueError("Duplicate prepared output")
            prepared[job] = e
        for e in self.events("reservation"):
            reservations.setdefault(e["payload"]["job"], []).append(e)
        for e in self.events("result"):
            i = e["payload"]["job"]
            if i in results or e["name"] != reservations[i][-1]["name"]:
                raise ValueError("Duplicate or stale result")
            results[i] = e["payload"]["artifacts"]["raw"]
        for i, j in enumerate(jobs):
            attempts = reservations.get(i, [])
            last = attempts[-1] if attempts else None
            if i in prepared:
                ready = prepared[i]
                if (ready["name"] != j["attempt"] or j["status"] not in ("RESULT_READY","COMPLETED","CANCELLED")
                        or (i in results and results[i] != ready["payload"]["artifacts"]["raw"])):
                    raise ValueError("Prepared output mismatch")
            elif j["status"] == "RESULT_READY":
                raise ValueError("Missing prepared output")
            if (i != j["id"] or j["seed"] != p["cases"][i]["seed"]
                    or len(attempts) != j["tries"] or j["attempt"] != (last["name"] if last else None)
                    or (last and last["payload"]["owner"] != j["owner"])
                    or (j["status"] == "COMPLETED") != (i in results)
                    or j["result"] != results.get(i)):
                raise ValueError("Queue differs from ledger")
        if isinstance(p,dict) and p.get("schema") == 2 and self.events("decision"):
            from .inference import verify_statistics
            verify_statistics(self,p)
        return receipt

    def spent(self):
        return self.sql("SELECT count(*) FROM journal WHERE kind='reservation'").fetchone()[0] * self.frozen()["timeout"]

    def guard_path(self, job):
        return self.root / f"execution-{job}.sqlite3"

    def _apply_ready(self, job, attempt):
        # Only a previously accepted, immutable receipt may cross lease expiry.
        row = self.sql("SELECT * FROM jobs WHERE id=? AND attempt=?", (job, attempt)).fetchone()
        if not row or row["status"] != "RESULT_READY":
            return False
        event = self.sql("SELECT digest,payload FROM journal WHERE kind='result_ready' AND name=?",
                         (attempt,)).fetchone()
        if not event:
            raise ValueError("Missing prepared output")
        data = json.loads(event["payload"])
        raw = data["artifacts"]["raw"]
        if data["job"] != job or data["seed"] != row["seed"]:
            raise ValueError("Prepared output binding mismatch")
        self.get(raw)
        self.sql("UPDATE jobs SET result=?,status='COMPLETED' WHERE id=?", (raw, job))
        self.record("result", attempt, {"raw": raw}, [event["digest"]], job=job, seed=row["seed"])
        return True

    def _recover(self, p):
        for row in self.sql("SELECT id,attempt FROM jobs WHERE status='RESULT_READY'").fetchall():
            self._apply_ready(row["id"], row["attempt"])
        now = self.clock()
        for r in self.sql("SELECT * FROM jobs WHERE status IN ('RUNNING','CHECKPOINTED') AND expires<=?", (now,)).fetchall():
            guard = self.guard_path(r["id"])
            if guard.exists():
                try:
                    arm(guard, None)
                except sqlite3.OperationalError as exc:
                    if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                        continue  # Orphan worker still owns the local execution lock.
                    raise
            self._failure(p, r, "lease_expired")

    def _failure(self, p, row, reason):
        retry = reason in ("lease_expired", "infrastructure", "interrupted") and row["tries"] <= p["retries"]
        status = "RETRY_PENDING" if retry else "FAILED"
        self.sql("UPDATE jobs SET status=? WHERE id=?", (status, row["id"]))
        receipt = self.sql("SELECT digest FROM journal WHERE kind='reservation' AND name=?", (row["attempt"],)).fetchone()
        self.record("failure", row["attempt"], parents=[receipt[0]],
                    job=row["id"], reason=reason, status=status)
        if not retry and self.stage == "DEVELOPMENT":
            self.transition("FAILED", reason)

    def claim(self, owner="local"):
        with self.transaction():
            if self.stage != "DEVELOPMENT":
                return None
            p = self.frozen()
            if p["schema"] == 2 and not self.trusted_python:
                raise ValueError("Review frozen code first, then supply --trusted-python")
            self._recover(p)
            if policy("development", self.stage) != "ALLOW":
                return None
            row = self.sql("""SELECT * FROM jobs WHERE status IN ('QUEUED','RETRY_PENDING')
                              ORDER BY tries,id LIMIT 1""").fetchone()
            if not row:
                return None
            if self.sql("SELECT 1 FROM journal WHERE kind='result' AND json_extract(payload,'$.job')=?", (row["id"],)).fetchone():
                raise ValueError("Job already applied")
            cost = p["timeout"]
            if self.spent() + cost > p["budget"]["cpu"]:
                if not self.sql("SELECT 1 FROM jobs WHERE status IN ('RUNNING','CHECKPOINTED')").fetchone():
                    self.transition("HOLD", "CPU reservation exhausted")
                return None
            job, attempt = row["id"], uid()
            req = inputs(p, job)
            bindings = self.last("project")["payload"]["artifacts"]
            refs = dict(input=self.object(req), protocol=bindings["protocol"], environment=bindings["environment"])
            if p["schema"] == 2:
                refs["worker_source"] = bindings["worker_source"]
            if row["checkpoint"]:
                cp = self.json(row["checkpoint"])
                if (cp["bindings"] != refs or cp["job"] != job or cp["attempt"] != row["attempt"]
                        or cp["version"] != 1 or cp["rows"] != simulate(req, True)):
                    raise ValueError("Incompatible checkpoint")
                refs["checkpoint"] = row["checkpoint"]
                req["rows"] = cp["rows"]
            now = self.clock()
            expiry = now + min(3, cost)
            self.sql("""UPDATE jobs SET status='RUNNING',attempt=?,owner=?,expires=?,deadline=?,
                        tries=tries+1,checkpoint=NULL WHERE id=?""", (attempt, owner, expiry, now+cost, job))
            receipt = self.record("reservation", attempt, refs, [self.last("stage")["digest"]],
                                  job=job, owner=owner, expires=expiry, deadline=now+cost,
                                  cpu_reserved=cost, cpu_measured=None, tokens=0, seed=row["seed"])
            return Attempt(job, attempt, owner, req, receipt)

    def _live(self, a):
        row = self.sql("SELECT * FROM jobs WHERE id=?", (a.job,)).fetchone()
        if (row and row["attempt"] == a.attempt and row["owner"] == a.owner
                and row["status"] in ("RUNNING", "CHECKPOINTED")
                and row["expires"] > self.clock() and self.stage == "DEVELOPMENT"):
            link = self.sql("SELECT digest FROM journal WHERE kind='reservation' AND name=?", (a.attempt,)).fetchone()
            if link and link[0] == a.receipt:
                return row
        return None

    def heartbeat(self, a):
        with self.transaction():
            r = self._live(a)
            if not r:
                return False
            now = self.clock()
            expires = min(now + 3, r["deadline"])
            self.sql("UPDATE jobs SET expires=? WHERE id=?", (expires, a.job))
            self.record("heartbeat", a.attempt, parents=[a.receipt], job=a.job, expires=expires)
            return True

    def checkpoint(self, a, rows):
        with self.transaction():
            if not self._live(a):
                raise ValueError("stale checkpoint")
            p = self.frozen()
            if p["worker"] != "oscillator" or rows != simulate(inputs(p, a.job), True):
                raise ValueError("invalid state")
            receipt = self.sql("SELECT payload FROM journal WHERE digest=?", (a.receipt,)).fetchone()
            refs = json.loads(receipt[0])["artifacts"]
            cp = self.object(dict(version=1, job=a.job, attempt=a.attempt, bindings={
                k:refs[k] for k in ("protocol","environment","input")}, rows=rows, progress=len(rows)-1))
            self.sql("UPDATE jobs SET checkpoint=?,status='CHECKPOINTED' WHERE id=?", (cp, a.job))
            self.record("checkpoint", a.attempt, {"checkpoint":cp}, [a.receipt], job=a.job)
            return cp

    def submit(self, a, rows=None, failure=None):
        return self._finish(a, rows, failure, None)

    def _finish(self, a, rows, failure, usage, stdout=None):
        with self.transaction():
            parents = [a.receipt]
            if usage is not None:
                parents.append(self.record("usage", a.attempt, parents=[a.receipt], job=a.job, **usage))
            r = self._live(a)
            if not r:
                current = self.sql("SELECT * FROM jobs WHERE id=?", (a.job,)).fetchone()
                # A heartbeat can lose the lease at the wall deadline just before
                # the monotonic timeout fires. Retain that attempt's failure.
                timed_out = failure == "timeout" or (
                    failure == "interrupted" and current and self.clock() >= current["deadline"])
                if (timed_out and current and current["attempt"] == a.attempt and current["owner"] == a.owner
                        and current["status"] in ("RUNNING","CHECKPOINTED") and self.stage=="DEVELOPMENT"):
                    self._failure(self.frozen(), current, "timeout")
                    return False
                self.record("rejected", a.attempt, parents=[self.last("stage")["digest"]],
                            job=a.job, reason="stale or duplicate")
                return False
            p = self.frozen()
            if p["schema"] == 2:
                if stdout is not None:
                    parents.append(self.record("worker_output", a.attempt, {"stdout":self.put(stdout)},
                                               [a.receipt],job=a.job))
                if not failure and (usage is None or stdout is None):
                    raise ValueError("Missing supervised Python output")
            if failure:
                if failure not in ("infrastructure", "interrupted", "scientific", "timeout"):
                    raise ValueError("Unknown failure")
                self._failure(p, r, failure)
                return False
            valid = (valid_output(p, a.job, rows) if p["schema"] == 2
                     else encode(rows) == encode(simulate(inputs(p, a.job))))
            if not valid:
                self.record("invalid", a.attempt, {"raw": self.object(rows)}, [a.receipt])
                self._failure(p, r, "scientific")
                return False
            raw = self.object(rows)
            if not self._live(a):
                self._failure(p, r, "timeout")
                return False
            self.sql("UPDATE jobs SET status='RESULT_READY' WHERE id=?", (a.job,))
            self.record("result_ready", a.attempt, {"raw": raw}, parents, job=a.job, seed=r["seed"])
        with self.transaction():
            if self.stage == "DEVELOPMENT":
                self._apply_ready(a.job, a.attempt)
            return True

    def command(self, a):
        # Windows venv launchers otherwise report the redirector's resources.
        interpreter = sys._base_executable if sys.platform == "win32" else sys.executable
        return [interpreter, "-I", str(Path(__file__).with_name("worker.py")),
                str(self.guard_path(a.job)), a.attempt]

    def run_one(self, owner="local"):
        a = self.claim(owner)
        if not a:
            return False
        with self.transaction():
            row = self._live(a)
            if not row:
                return False
            arm(self.guard_path(a.job), a.attempt)
        usage = rows = output = None
        try:
            command = self.command(a)
            key = self.last("project")["payload"]["artifacts"].get("worker_source")
            with tempfile.TemporaryDirectory() as tmp:
                if key:
                    source = Path(tmp)/"worker.py"
                    source.write_bytes(self.get(key))
                    command.insert(2, "-S")
                    command.extend([str(source), key])
                output, failure, usage = supervise(
                    command, encode(a.request), row["deadline"] - self.clock(),
                    lambda: self.heartbeat(a), cwd=tmp)
            if key and failure == "infrastructure" and usage["exit_code"] > 0:
                failure = "scientific"
            if not failure:
                try:
                    if len(output) > 4*1024*1024:
                        raise ValueError("Oversized worker output")
                    rows = strict_json(output)
                except (ValueError, RecursionError):
                    failure = "scientific"
        except OSError:
            failure = "infrastructure"
        return self._finish(a, rows, failure, usage, output)

    def resume(self, limit=512):
        """Wait for outstanding leases on restart, bounded by one protocol timeout."""
        self.verify()
        if self.stage != "DEVELOPMENT":
            return 0
        end = time.monotonic() + self.frozen()["timeout"] + 1
        done = 0
        while done < limit and self.stage == "DEVELOPMENT":
            if self.run_one("recovery"):
                done += 1
                continue
            active = self.sql("SELECT 1 FROM jobs WHERE status IN ('RUNNING','CHECKPOINTED','RETRY_PENDING','RESULT_READY')").fetchone()
            if not active or time.monotonic() >= end:
                break
            time.sleep(.15)
        return done

    def drain(self, limit=512):
        self.verify()
        done = 0
        for _ in range(limit):
            if not self.run_one():
                break
            done += 1
        return done
