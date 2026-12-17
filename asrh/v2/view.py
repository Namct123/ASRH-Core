"""Shared, read-only CLI and dashboard projection."""
from contextlib import closing
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import shutil

from .queue import Queue

ACTIONS = {"PREFLIGHT":"protocol lock", "PROTOCOL_LOCKED":"workflow start",
           "PAUSED":"workflow resume", "DEVELOPMENT":"worker start",
           "DEVELOPMENT_REVIEW":"human review"}


def snapshot(q):
    with q.transaction():
        audit = q.verify()
        origin = q.last("project")
        p = q.json(origin["payload"]["artifacts"]["protocol"])
        events = q.events()
        jobs = q.jobs()
        decision = q.events("decision")
        metrics = q.events("metrics")
        used = sum(e["payload"]["cpu_reserved"] for e in q.events("reservation"))
        usage = [e["payload"] for e in events if e["kind"] == "usage"]
        cpu = [u["cpu_seconds"] for u in usage if u["cpu_seconds"] is not None]
        rss = [u["peak_rss_bytes"] for u in usage if u["peak_rss_bytes"] is not None]
        beats = [e for e in events if e["kind"] == "heartbeat"]
        total = p.get("budget",{}).get("cpu",0)
        return dict(project=q.project, question=p.get("question",""), stage=q.stage,
                    next=ACTIONS.get(q.stage,"inspect"), reason=q.last("stage")["payload"]["reason"],
                    preflight=origin["payload"]["preflight"], protocol=origin["payload"]["artifacts"]["protocol"],
                    worker_source=origin["payload"]["artifacts"].get("worker_source"),
                    synthetic=p.get("synthetic",True),
                    jobs=jobs, completed=sum(j["status"]=="COMPLETED" for j in jobs),
                    failed=sum(j["status"]=="FAILED" for j in jobs), failures=len(q.events("failure")),
                    last_checkpoint=next((e["digest"] for e in reversed(events) if e["kind"]=="checkpoint"),None),
                    cpu_reserved=used, cpu_budget=total, tokens=0, measured_cpu=sum(cpu) if cpu else None,
                    peak_rss_bytes=max(rss, default=None), measured_attempts=len(cpu),
                    reserved_attempts=len(q.events("reservation")), heartbeats=len(beats),
                    last_heartbeat=beats[-1]["at"] if beats else None,
                    disk_free=shutil.disk_usage(q.root).free, integrity=audit,
                    decision=decision[-1]["name"] if decision else None,
                    metrics=q.json(metrics[-1]["payload"]["artifacts"]["metrics"]) if metrics else [],
                    recent=[dict(kind=e["kind"],id=e["digest"],at=e["at"]) for e in events[-6:]])


def page(s):
    cards = [("Hoàn tất",f'{s["completed"]} / {len(s["jobs"])}'), ("Job lỗi",s["failed"]),
             ("Lượt gián đoạn / lỗi",s["failures"]), ("CPU đặt trước (s)",f'{s["cpu_reserved"]} / {s["cpu_budget"]}')]
    cpu = "—" if s["measured_cpu"] is None else f'{s["measured_cpu"]:.4f}'
    rss = "—" if s["peak_rss_bytes"] is None else f'{s["peak_rss_bytes"]/1048576:.2f}'
    cards.extend([("CPU đã đo (s)", cpu), ("RAM đỉnh mỗi worker (MiB)", rss),
                  ("Lượt đo CPU", f'{s["measured_attempts"]} / {s["reserved_attempts"]}'),
                  ("Heartbeat", s["heartbeats"])])
    blocks = "".join(f"<article>{k}<b>{v}</b></article>" for k,v in cards)
    stats = s["metrics"] if isinstance(s["metrics"],dict) else None
    bars = "" if stats else "".join(f'<p>c = {m["c"]} N·s/m &nbsp; <meter min="0" max="1" value="{m["terminal_m"]}"></meter> {m["terminal_m"]:.6f} m</p>' for m in s["metrics"])
    summary = ""
    if stats:
        summary = (f'<h3>{escape(stats["metric"])} · {escape(stats["unit"])}</h3>'
                   f'<p>Chênh lệch {stats["effect"]:.6g} · CI {stats["plan"]["confidence"]:.0%} '
                   f'{stats["ci"]} · p = {stats["p_value"]:.6g}</p>')
    return f"""<!doctype html><html lang="vi"><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="10"><title>ASRH · {s["project"]}</title>
<style>body{{margin:5% auto;padding:0 5%;max-width:1040px;background:#f4f7f8;color:#152c40;font:16px/1.55 system-ui}}
header{{border-bottom:1px solid #b8cace;padding-bottom:14px;letter-spacing:.1em;color:#006456}}
section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px}}
article,main,details{{background:white;padding:20px;border:1px solid #d6e1e4;border-radius:12px;margin:12px 0}}
b{{display:block;font-size:26px}}meter{{width:45%;height:22px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}
small{{color:#855116}} h1{{line-height:1.2}}summary{{cursor:pointer}}</style>
<header>ASRH &nbsp; / &nbsp; {s["project"]} &nbsp; · &nbsp; LOCAL</header>
<h1>{escape(str(s["question"]))}</h1><small>{"SYNTHETIC DEMONSTRATION · NOT SCIENTIFIC EVIDENCE" if s["synthetic"] else "LOCAL DEVELOPMENT · EXPLORATORY"}</small>
<p>{s["stage"]} · {escape(s["reason"])} → {s["next"]}</p><section>{blocks}</section>
<main>Kiểm tra giao thức · {s["preflight"]} &nbsp; / &nbsp; Kết quả · {s["decision"] or "—"}
{"<h3>Độ lớn chuyển vị cuối (m)</h3>" if bars else ""}{bars}{summary}</main>
<details><summary>Job, checkpoint và bằng chứng đã kiểm tra</summary><pre>{escape(json.dumps(s,indent=2))}</pre></details></html>"""


def server(root, project, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"):
                return self.send_error(403)
            if self.path not in ("/", "/api/status"):
                return self.send_error(404)
            try:
                with closing(Queue(root, project)) as q:
                    s = snapshot(q)
            except Exception:
                return self.send_error(503, "Integrity or storage error")
            api = self.path != "/"
            body = (json.dumps(s) if api else page(s)).encode()
            self.send_response(200)
            self.send_header("Content-Type", ("application/json" if api else "text/html")+"; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
