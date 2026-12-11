"""Jarvis website + API (stdlib http.server) with a Host-header guard.

Routes:
  GET  /                 landing page (web/home.html)
  GET  /console          voice console (web/console.html)
  GET  /office           3D Agent Office, live farm data (web/office.html)
  GET  /town             Christmas Agent Town (3D island), live farm data (web/town.html)
  GET  /chart            live equity curves (web/chart.html)
  GET  /mnq              MNQ day-trade panel (web/mnq.html)
  GET  /api/mnq          MNQ plan / sized order / Time Machine odds (read only)
  GET  /api/mnq/events   what each desk agent did, step by step (?after=N, ?run=ID; read only)
  GET  /api/duties       the agents' real standing jobs, start/done events (?after=N; read only)
  GET  /api/equity       logged equity time series (real points only)
  GET  /api/status       farm status JSON (real data only)
  GET  /api/history      last conversation turns
  POST /api/ask          {"text": "..."} -> brain answer (never acts)
  GET  /healthz          plain "ok"

Binds 127.0.0.1 only and rejects any request whose Host header is not localhost,
so a page on another origin cannot drive it.
"""
import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import brain, config, duties, equity, mnq, status

WEB = os.path.join(config.HERE, "web")
_ALLOWED_HOSTS = None  # filled in by serve()


class Handler(BaseHTTPRequestHandler):
    server_version = "Jarvis/1.0"

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost", "")

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _guard(self):
        if not self._host_ok():
            self._send(403, {"error": "forbidden host"}, "application/json")
            return False
        return True

    def _file(self, name, ctype):
        path = os.path.join(WEB, name)
        if not os.path.exists(path):
            self._send(404, f"missing {name}", "text/plain")
            return
        with open(path, "rb") as fh:
            self._send(200, fh.read().decode("utf-8"), ctype)

    def do_GET(self):
        if not self._guard():
            return
        cfg = config.load()
        if self.path in ("/", "/index.html"):
            self._file("home.html", "text/html; charset=utf-8")
        elif self.path.rstrip("/") == "/console":
            self._file("console.html", "text/html; charset=utf-8")
        elif self.path.rstrip("/") == "/office":
            self._file("office.html", "text/html; charset=utf-8")
        elif self.path.rstrip("/") == "/town":
            self._file("town.html", "text/html; charset=utf-8")
        elif self.path.rstrip("/") == "/chart":
            self._file("chart.html", "text/html; charset=utf-8")
        elif self.path.rstrip("/") == "/mnq":
            self._file("mnq.html", "text/html; charset=utf-8")
        elif self.path == "/api/mnq":
            self._send(200, mnq.summary(cfg))
        elif self.path.split("?")[0] == "/api/mnq/events":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            self._send(200, mnq.events((q.get("after") or ["0"])[0], (q.get("run") or [None])[0]))
        elif self.path.split("?")[0] == "/api/duties":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            self._send(200, duties.events((q.get("after") or ["0"])[0]))
        elif self.path == "/api/equity":
            self._send(200, equity.series(cfg))
        elif self.path == "/api/status":
            self._send(200, status.summary(cfg))
        elif self.path == "/api/history":
            self._send(200, {"turns": brain.history(cfg)})
        elif self.path == "/healthz":
            self._send(200, "ok", "text/plain")
        else:
            self._send(404, {"error": "not found", "path": self.path})

    def do_POST(self):
        if not self._guard():
            return
        cfg = config.load()
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            self._send(400, {"error": "bad json"})
            return
        if self.path == "/api/ask":
            self._send(200, brain.ask(cfg, data.get("text", "")))
        else:
            self._send(404, {"error": "not found", "path": self.path})

    def log_message(self, fmt, *args):  # keep the console quiet
        pass


def serve(cfg=None, open_browser=False, run_duties=True, duty_gap=8.0):
    cfg = cfg or config.load()
    httpd = ThreadingHTTPServer((cfg.host, cfg.jarvis_port), Handler)
    url = f"http://{cfg.host}:{cfg.jarvis_port}/"
    print(f"Jarvis serving {url}  (console at {url}console)")
    if run_duties:   # the town's agents run their standing jobs for real (read-only) while the site is up
        import threading
        threading.Thread(target=duties.run, kwargs=dict(cfg=cfg, gap=duty_gap, quiet=True), daemon=True, name="duties").start()
        print("Duty runner on: the town's agents run their real jobs (read-only); --no-duties to turn it off")
    if open_browser:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nJarvis stopped.")
    finally:
        httpd.server_close()
