"""Local read-only dashboard for a single campaign."""

from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

from .campaign import status


def serve(directory, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ("/", "/api/status"):
                self.send_error(404)
                return
            try:
                data = status(directory)
            except (OSError, ValueError):
                self.send_error(503, "Campaign unavailable")
                return
            title = escape(data["protocol"]["id"])
            payload = json.dumps(data, indent=2)
            content_type = "application/json"
            if self.path == "/":
                payload = (
                    '<!doctype html><html lang="en"><meta charset="utf-8">'
                    f"<title>ASRH · {title}</title><h1>{title}</h1>"
                    f"<pre>{escape(payload)}</pre></html>"
                )
                content_type = "text/html; charset=utf-8"
            body = payload.encode()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"ASRH dashboard: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
