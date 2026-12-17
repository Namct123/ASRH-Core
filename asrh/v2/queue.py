"""Transactional reservations. Only the holder of a live attempt can commit."""
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
import time

from ..lab import child_environment
from ..ledger import encode
from .protocol import policy
from .store import Project, uid
from .worker import simulate


@dataclass(frozen=True)
class Attempt:
    job: int
    attempt: str
    owner: str
    request: dict
    receipt: str


def inputs(p, i):
    case = p["cases"][i]
    req = dict(worker=p["worker"], seed=case["seed"])
    if p["worker"] == "oscillator":
        req.update(c=case["c"], steps=p["steps"], dt=p["duration"]/p["steps"])
    return req


class Queue(Project):
    clock = staticmethod(time.time)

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
            if (i != j["id"] or j["seed"] != p["cases"][i]["seed"]
                    or len(attempts) != j["tries"] or j["attempt"] != (last["name"] if last else None)
                    or (last and last["payload"]["owner"] != j["owner"])
                    or (j["status"] == "COMPLETED") != (i in results)
                    or j["result"] != results.get(i)):
                raise ValueError("Queue differs from ledger")
        return receipt

    def spent(self):
        return self.sql("SELECT count(*) FROM journal WHERE kind='reservation'").fetchone()[0] * self.frozen()["timeout"]

    def _recover(self, p):
        now = self.clock()
        for r in self.sql("SELECT * FROM jobs WHERE status IN ('RUNNING','CHECKPOINTED') AND expires<=?", (now,)).fetchall():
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
            self.sql("UPDATE jobs SET expires=? WHERE id=?", (min(now+3, r["deadline"]), a.job))
            self.record("heartbeat", a.attempt, parents=[a.receipt], job=a.job)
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
        with self.transaction():
            r = self._live(a)
            if not r:
                current = self.sql("SELECT * FROM jobs WHERE id=?", (a.job,)).fetchone()
                if (failure == "timeout" and current and current["attempt"] == a.attempt
                        and current["status"] in ("RUNNING","CHECKPOINTED") and self.stage=="DEVELOPMENT"):
                    self._failure(self.frozen(), current, "timeout")
                    return False
                self.record("rejected", a.attempt, parents=[self.last("stage")["digest"]],
                            job=a.job, reason="stale or duplicate")
                return False
            p = self.frozen()
            if failure:
                if failure not in ("infrastructure", "interrupted", "scientific", "timeout"):
                    raise ValueError("Unknown failure")
                self._failure(p, r, failure)
                return False
            if encode(rows) != encode(simulate(inputs(p, a.job))):
                self.record("invalid", a.attempt, {"raw": self.object(rows)}, [a.receipt])
                self._failure(p, r, "scientific")
                return False
            raw = self.object(rows)
            if not self._live(a):
                self._failure(p, r, "timeout")
                return False
            self.sql("UPDATE jobs SET result=?,status='COMPLETED' WHERE id=?", (raw, a.job))
            self.record("result", a.attempt, {"raw": raw}, [a.receipt], job=a.job, seed=r["seed"])
            return True

    def run_one(self, owner="local"):
        a = self.claim(owner)
        if not a:
            return False
        try:
            proc = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("worker.py"))],
                                  input=encode(a.request), capture_output=True, env=child_environment(),
                                  timeout=self.frozen()["timeout"], check=True)
            rows = json.loads(proc.stdout)
        except subprocess.TimeoutExpired:
            return self.submit(a, failure="timeout")
        except (OSError, subprocess.CalledProcessError, ValueError):
            return self.submit(a, failure="infrastructure")
        return self.submit(a, rows)

    def drain(self, limit=512):
        self.verify()
        done = 0
        for _ in range(limit):
            if not self.run_one():
                break
            done += 1
        return done
