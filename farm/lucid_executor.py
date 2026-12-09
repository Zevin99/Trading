#!/usr/bin/env python3
"""Topstep farm executor — serves the 3D farm page, Foreman, and the paper book feed.

Ports the original lucid_executor.py :8790 server, MINUS the NinjaTrader live-data
layer. There is no NT log reading and no live feed here: the executor serves a
**paper book** stored in state/farm_feed.json and never invents trades or P&L. On
first run it seeds the book from state/farm_feed.sample.json (the real carried-over
paper state: $25,000, 0 trades, $0 payouts, strategy idle).

Routes (bind 127.0.0.1 only, Host-header guarded):
  GET /              3D/2D farm scene (web/prop_farm_3d.html)
  GET /foreman       Foreman Q&A page (web/foreman.html)
  GET /api/farm      the paper book + derived fields (progress, buffer)
  GET /healthz       "ok"

Usage:
  python lucid_executor.py watch [--port 8790]   serve
  python lucid_executor.py seed                  (re)create farm_feed.json from the sample
  python lucid_executor.py show                  print the current book
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
STATE = os.path.join(HERE, "state")
FEED = os.path.join(STATE, "farm_feed.json")
SAMPLE = os.path.join(STATE, "farm_feed.sample.json")
DEFAULT_PORT = 8790


def seed(force=False):
    os.makedirs(STATE, exist_ok=True)
    if os.path.exists(FEED) and not force:
        return False
    with open(SAMPLE, encoding="utf-8") as fh:
        book = json.load(fh)
    with open(FEED, "w", encoding="utf-8") as fh:
        json.dump(book, fh, indent=2)
    return True


def load_book():
    path = FEED if os.path.exists(FEED) else SAMPLE
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def farm_feed():
    """The paper book plus derived, non-fabricated fields."""
    b = load_book()
    bal = b.get("balance")
    start = b.get("starting_balance")
    target = b.get("target")
    floor = b.get("trailing_floor")
    derived = {}
    if isinstance(bal, (int, float)) and isinstance(target, (int, float)) and isinstance(start, (int, float)):
        span = target - start
        derived["progress_to_target"] = round((bal - start) / span, 4) if span else None
    if isinstance(bal, (int, float)) and isinstance(floor, (int, float)):
        derived["buffer_to_floor"] = round(bal - floor, 2)
    b["derived"] = derived
    return b


class Handler(BaseHTTPRequestHandler):
    server_version = "LucidExecutor/1.0"

    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost", "")

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")  # farm page reads sibling feeds
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        p = os.path.join(WEB, name)
        if not os.path.exists(p):
            self._send(404, f"missing {name}", "text/plain"); return
        with open(p, "rb") as fh:
            self._send(200, fh.read().decode("utf-8"), ctype)

    def do_GET(self):
        if not self._host_ok():
            self._send(403, {"error": "forbidden host"}); return
        if self.path in ("/", "/index.html"):
            self._file("prop_farm_3d.html", "text/html; charset=utf-8")
        elif self.path.rstrip("/") == "/foreman":
            self._file("foreman.html", "text/html; charset=utf-8")
        elif self.path == "/api/farm":
            self._send(200, farm_feed())
        elif self.path == "/healthz":
            self._send(200, "ok", "text/plain")
        else:
            self._send(404, {"error": "not found", "path": self.path})

    def log_message(self, *a):
        pass


def watch(port=DEFAULT_PORT):
    seed()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Farm executor serving http://127.0.0.1:{port}/  (foreman at /foreman, feed at /api/farm)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nexecutor stopped")
    finally:
        httpd.server_close()


def main(argv):
    cmd = argv[0] if argv else "watch"
    if cmd == "watch":
        port = DEFAULT_PORT
        if "--port" in argv:
            port = int(argv[argv.index("--port") + 1])
        watch(port)
    elif cmd == "seed":
        print("seeded farm_feed.json" if seed(force=True) else "no change")
    elif cmd == "show":
        print(json.dumps(farm_feed(), indent=2))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
