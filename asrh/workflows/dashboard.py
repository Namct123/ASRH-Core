"""Local read-only dashboard backed by campaign data."""

from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

from .campaign import Campaign
from .ledger import Ledger


def render(data):
    sections = (
        ("Quality gates", data["gates"]), ("Laboratory budget", data["budget"]),
        ("Running agents and jobs", {"agents": data["running_agents"], "jobs": data["active_jobs"]}),
        ("Next stage", data["next_stage"]), ("Hypothesis ranking", data.get("tournament")),
        ("Experiment attempts", data["experiments"]), ("Evidence ledger", data["evidence"]),
        ("Central claim", data.get("claim")), ("Reproduction", data.get("reproduction")),
        ("Reviewer findings", data.get("reviews")), ("Manuscript versions", data["manuscript_versions"]),
        ("Scientific limitations", data.get("protocol", {}).get("threats")),
    )
    panels = "".join(
        f"<details{' open' if i < 2 else ''}><summary>{label}</summary>"
        f"<pre>{escape(json.dumps(value, indent=2))}</pre></details>"
        for i, (label, value) in enumerate(sections) if value is not None)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ASRH campaign</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#f0f5f3;color:#172c2c;font:16px system-ui,sans-serif}}
main{{max-width:1050px;margin:auto;padding:48px 20px}} h1{{margin:0;font-size:clamp(28px,6vw,52px)}}
header{{border-bottom:2px solid #9dbbb5;padding-bottom:22px;margin-bottom:18px}}
details{{background:#fff;border:1px solid #c5d7d1;border-radius:9px;padding:14px 18px;margin:8px 0}}
summary{{cursor:pointer;font-weight:650}} pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}}
</style><main><header><h1>{escape(data["campaign"])}</h1>
<p>{escape(data["state"])} · {'Offline demonstration' if data['demo'] else 'Research campaign'}{' · Paused' if data['paused'] else ''}</p>
</header>{panels}</main></html>"""


def serve(path, port):
    from .cli import snapshot

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ("/", "/api/status"):
                self.send_error(404)
                return
            ledger = None
            try:
                ledger = Ledger(path)
                data = snapshot(Campaign(ledger))
            except (OSError, ValueError):
                self.send_error(503, "Campaign unavailable")
                return
            finally:
                if ledger is not None:
                    ledger.close()
            api = self.path == "/api/status"
            body = (json.dumps(data) if api else render(data)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json" if api else "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"ASRH dashboard: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
