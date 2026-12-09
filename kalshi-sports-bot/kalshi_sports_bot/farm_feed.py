"""Read-only feed server for the Kalshi "sports park" (:8060).

Serves GET /api/kalshi — a paper snapshot (sports + states) the farm 3D scene polls.
No network, no keys, CORS * so the farm page can read it. Host-header guarded.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, engine


def sport_display_name(key):
    return {"nfl": "NFL", "nba": "NBA", "nhl": "NHL",
            "soccer_epl": "EPL", "soccer_ucl": "UCL"}.get(key, key.upper())


def make_handler(cfg):
    class Handler(BaseHTTPRequestHandler):
        server_version = "KalshiFarm/1.0"

        def _host_ok(self):
            return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost", "")

        def _send(self, code, body):
            body = json.dumps(body).encode() if not isinstance(body, bytes) else body
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self._host_ok():
                self._send(403, {"error": "forbidden host"}); return
            if self.path in ("/api/kalshi", "/api/kalshi/"):
                snap = engine.farm_snapshot(cfg)
                for s in snap["sports"]:
                    s["name"] = sport_display_name(s["key"])
                self._send(200, snap)
            elif self.path == "/healthz":
                self._send(200, {"ok": True})
            else:
                self._send(404, {"error": "not found"})

        def log_message(self, *a):
            pass
    return Handler


def serve(cfg, port=8060):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(cfg))
    print(f"Kalshi farm feed http://127.0.0.1:{port}/api/kalshi")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nkalshi feed stopped")
    finally:
        httpd.server_close()
