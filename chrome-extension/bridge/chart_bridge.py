#!/usr/bin/env python3
"""
chart_bridge.py - the "brain" for the TradingView Pixel Mascot extension, with no API key.

The extension takes a clean screenshot of your chart and POSTs it to this program on your own computer.
This program hands the picture to Claude, gets back the JSON the mascot understands, and returns it.
Claude is reached through the Claude Code command line (`claude -p`), which signs in with your Claude
subscription, so no Anthropic API key is needed. (An API key still works: --backend api.)

Python 3.8+, standard library only. Nothing to pip install.

  1. Install Claude Code and sign in once:   npm install -g @anthropic-ai/claude-code    then run:  claude
  2. Start the bridge:                        python chart_bridge.py --serve
  3. In the extension popup (Python bridge section) tick "Use the Python bridge", paste the token the bridge printed,
     press Save, then Test connection.  After that Scan Now and Auto-Scan work by themselves.

One-off check of a saved screenshot (no extension, no server):
                                             python chart_bridge.py --image chart.png

Safety: the server listens on 127.0.0.1 only, rejects any request without the secret token (so a web page
cannot make it spend your Claude usage), rejects foreign Host headers, caps the upload size and runs one reading at a time.
Each reading is one call to Claude and counts against your plan's usage, so keep auto-scan at 60 s or slower.
"""
import argparse
import base64
import hmac
import http.server
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

# ------------------------------------------------------------------ the instructions (identical to the extension's)

PROMPT_LINES = [
    "You are a price-action analyst reading ONE screenshot of a TradingView chart.",
    "The trader day-trades NQ and MNQ (Nasdaq-100 E-mini / Micro futures) intraday.",
    "",
    "WHAT TO LOOK FOR (only what is actually visible in the image):",
    "- Swing highs and swing lows: clear local pivots.",
    "- Liquidity sweeps: a wick that pokes through an obvious prior swing high/low, session high/low or equal highs/lows and then closes back inside.",
    "  Sell-side sweep = takes out lows. Buy-side sweep = takes out highs.",
    "- Fair Value Gaps / imbalances: three candles where the wicks of candle 1 and candle 3 do not overlap, leaving a gap across candle 2.",
    "  Bullish FVG: candle 1 high is below candle 3 low. Bearish FVG: candle 1 low is above candle 3 high. Shaded FVG boxes from an indicator count too.",
    "- Session highs/lows: Asia, London, premarket, prior-day high/low lines that are labelled or obvious.",
    "- The 9:30 AM New York open: the cash-open candle, the opening range, an open-price line or a session break.",
    "  Only mention the open if the time axis or an indicator makes 09:30 New York identifiable. The chart time zone may not be New York, so never assume it.",
    "",
    "COORDINATES (critical):",
    "x_pct and y_pct locate the exact thing you point at as a percentage of the WHOLE IMAGE.",
    "x_pct 0 = left edge of the image, 100 = right edge. y_pct 0 = top edge of the image, 100 = bottom edge.",
    "The image includes TradingView's toolbars, legend, the price scale on the right and the time axis at the bottom, so the candles only fill part of the image.",
    "Measure against the whole image, never against the plot area.",
    "Where to point: sweep = the tip of the wick that took the level; FVG = the middle of the gap between the two wicks;",
    "session or swing level = the level line at the horizontal position of the candle that interacted with it.",
    "Use one decimal place at most.",
    "",
    "STATE RULES:",
    "- \"alert\": ONLY when a clear sweep, FVG or key-level interaction is visible among the most recent candles (the right edge of the chart) right now.",
    "  Setups far to the left that already played out are not alerts.",
    "- \"watching\": the chart is readable and is an index future, structure is forming or levels are nearby, but nothing is triggering right now.",
    "- \"invalidated\": there is no valid setup. Use it when the chart is blank, loading or unreadable, when it is not a price chart,",
    "  when the symbol is clearly not an index future (NQ, MNQ, ES, MES, YM, RTY and similar are fine) - say so in reason - or when the setup you can see has clearly failed.",
    "- When unsure between \"alert\" and \"watching\", choose \"watching\". A false alert costs the trader money; a missed one costs nothing.",
    "- When state is not \"alert\", set x_pct and y_pct to 50.",
    "",
    "OTHER RULES:",
    "- If several charts are shown, analyse the largest one but still measure coordinates against the whole image.",
    "- Read the symbol and timeframe from the chart legend or header (for example \"NQ1!\" and \"5m\"). Use \"unknown\" if you cannot read them.",
    "- Use only prices you can actually read in the image. Never invent numbers.",
    "- Describe, do not advise: no entries, targets, stops or buy/sell instructions.",
    "- pattern: a short label such as \"Sell-side Liquidity Sweep + Bullish FVG\". For watching or invalidated, name the structure or write \"No setup\".",
    "- confidence: \"high\" only if the evidence is unambiguous at this zoom level, \"medium\" if reasonable, \"low\" if it is a stretch.",
    "- reason: at most 18 words naming the exact candle or level.",
    "",
    "OUTPUT: respond with ONLY one raw JSON object. No markdown, no code fences, no text before or after it.",
    "{",
    "  \"state\": \"alert\" | \"watching\" | \"invalidated\",",
    "  \"ticker\": \"string\",",
    "  \"timeframe\": \"string\",",
    "  \"pattern\": \"string\",",
    "  \"x_pct\": number between 0 and 100,",
    "  \"y_pct\": number between 0 and 100,",
    "  \"confidence\": \"high\" | \"medium\" | \"low\",",
    "  \"reason\": \"max 18 words explaining the exact candle/level\"",
    "}"
]
SYSTEM_PROMPT = "\n".join(PROMPT_LINES)
USER_PROMPT = "Analyze this TradingView screenshot using the rules in your instructions. Reply with only the JSON object."

MAX_REASON_WORDS = 18
MAX_BODY_BYTES = 15 * 1024 * 1024
API_URL = "https://api.anthropic.com/v1/messages"
TOKEN_FILE = os.path.join(os.path.expanduser("~"), ".tv-mascot-bridge-token")


class ReadError(Exception):
    """A failure with a short code and a message a person can act on."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


# ------------------------------------------------------------------ turning Claude's text into the mascot's JSON

def extract_json(text):
    """The first complete {...} in the reply, even if Claude wrapped it in fences or chatter."""
    t = str(text or "").replace("```json", "").replace("```JSON", "").replace("```", "").strip()
    start = t.find("{")
    if start < 0:
        raise ReadError("parse", "Claude's reply had no JSON object: " + t[:120])
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(t[start:i + 1])
                except ValueError:
                    raise ReadError("parse", "Claude's JSON was malformed: " + t[start:start + 120])
    raise ReadError("parse", "Claude's JSON was cut off: " + t[start:start + 120])


def _clean(value, max_len):
    return " ".join(str(value if value is not None else "").split())[:max_len]


def normalize(raw):
    """The same rules as the extension: strict state, clamped coordinates, 18-word reason, no alert without coordinates."""
    if not isinstance(raw, dict):
        raise ReadError("parse", "Claude's reply was not a JSON object.")
    state = str(raw.get("state", "")).lower().strip()
    if state not in ("alert", "watching", "invalidated"):
        raise ReadError("parse", "Claude returned an unknown state: " + _clean(raw.get("state"), 30))
    try:
        x, y = float(raw.get("x_pct")), float(raw.get("y_pct"))
        has_xy = x == x and y == y and abs(x) != float("inf") and abs(y) != float("inf")
    except (TypeError, ValueError):
        x = y = 0.0
        has_xy = False
    if has_xy and x <= 1 and y <= 1 and (x % 1 != 0 or y % 1 != 0):
        x, y = x * 100, y * 100  # fractions (0.42) instead of percentages (42)
    conf = str(raw.get("confidence", "")).lower().strip()
    result = {
        "state": state,
        "ticker": _clean(raw.get("ticker"), 24) or "unknown",
        "timeframe": _clean(raw.get("timeframe"), 12) or "unknown",
        "pattern": _clean(raw.get("pattern"), 80) or ("Level interaction" if state == "alert" else "No setup"),
        "x_pct": round(min(100.0, max(0.0, x)), 2) if has_xy else 50.0,
        "y_pct": round(min(100.0, max(0.0, y)), 2) if has_xy else 50.0,
        "confidence": conf if conf in ("high", "medium", "low") else "low",
        "reason": " ".join(_clean(raw.get("reason"), 600).split(" ")[:MAX_REASON_WORDS]),
    }
    if state == "alert" and not has_xy:
        result["state"] = "watching"
        result["reason"] = "Alert dropped: Claude gave no usable coordinates."
    if not result["reason"]:
        result["reason"] = "Level interaction on the latest candles." if state == "alert" else "No reason given."
    return result


def image_type(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    raise ReadError("image", "That is not a PNG or JPEG image.")


# ------------------------------------------------------------------ backend 1: the Claude Code command line (no API key)

def ask_cli(image, cfg):
    exe = shutil.which(cfg.claude_cmd)
    if not exe:
        raise ReadError("no_cli", "Claude Code was not found (looked for '%s'). Install it with: npm install -g @anthropic-ai/claude-code "
                                  "then run `claude` once to sign in. Or use --backend api with an API key." % cfg.claude_cmd)
    # no tools (nothing for the model to run), no saved session; the picture goes in as part of the message
    cmd = [exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--tools", "", "--no-session-persistence"]
    if cfg.model:
        cmd += ["--model", cfg.model]
    if cfg.effort:
        cmd += ["--effort", cfg.effort]
    message = {"type": "user", "message": {"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": image_type(image), "data": base64.b64encode(image).decode("ascii")}},
        {"type": "text", "text": SYSTEM_PROMPT + "\n\n" + USER_PROMPT},
    ]}}
    workdir = tempfile.mkdtemp(prefix="tvm-bridge-")  # an empty folder, so no project files or CLAUDE.md are picked up
    try:
        proc = subprocess.run(cmd, input=(json.dumps(message) + "\n").encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              cwd=workdir, timeout=cfg.timeout)
    except subprocess.TimeoutExpired:
        raise ReadError("timeout", "Claude did not answer within %d s." % cfg.timeout)
    except OSError as err:
        raise ReadError("no_cli", "Could not start Claude Code: %s" % err)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    final = None
    for line in proc.stdout.decode("utf-8", "replace").splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("type") == "result":
            final = obj
    if final is None:
        tail = (proc.stderr.decode("utf-8", "replace").strip() or proc.stdout.decode("utf-8", "replace").strip())[-300:]
        raise ReadError("cli", "Claude Code gave no answer (exit %s). %s" % (proc.returncode, tail or "Run `claude` in a terminal once to make sure you are signed in."))
    text = str(final.get("result") or "")
    if final.get("is_error"):
        hint = " Run `claude` in a terminal and sign in." if any(w in text.lower() for w in ("login", "log in", "authenticat", "api key")) else ""
        raise ReadError("cli", "Claude Code reported an error: %s%s" % (text[:240] or final.get("subtype", "unknown"), hint))
    models = list((final.get("modelUsage") or {}).keys())
    return text, {"model": models[0] if models else "", "cost_usd": final.get("total_cost_usd")}


# ------------------------------------------------------------------ backend 2: the Messages API (needs ANTHROPIC_API_KEY)

def ask_api(image, cfg):
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise ReadError("no_key", "ANTHROPIC_API_KEY is not set (the api backend needs it).")
    body = {"model": cfg.model or "claude-sonnet-5-5", "max_tokens": 600, "output_config": {"effort": cfg.effort or "medium"},
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": image_type(image), "data": base64.b64encode(image).decode("ascii")}},
                {"type": "text", "text": USER_PROMPT}]}]}
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=cfg.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")[:240]
        raise ReadError("api", "Anthropic returned HTTP %d: %s" % (err.code, detail))
    except (urllib.error.URLError, OSError) as err:
        raise ReadError("network", "Could not reach api.anthropic.com: %s" % err)
    text = "\n".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise ReadError("api", "Claude's reply was empty (stop_reason: %s)." % data.get("stop_reason"))
    return text, {"model": data.get("model", ""), "cost_usd": None}


BACKENDS = {"cli": ask_cli, "api": ask_api}


def analyze(image, cfg):
    """One screenshot in, one normalized reading out."""
    started = time.time()
    text, meta = BACKENDS[cfg.backend](image, cfg)
    result = normalize(extract_json(text))
    meta = dict(meta, ms=int((time.time() - started) * 1000), backend=cfg.backend)
    return result, meta


# ------------------------------------------------------------------ the local server the extension talks to

class Bridge(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, handler, cfg, token):
        super().__init__(addr, handler)
        self.cfg = cfg
        self.token = token
        self.busy = threading.Lock()
        self.last_done = 0.0
        self.readings = 0


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "TVMascotBridge/1.0"

    def log_message(self, fmt, *args):  # we print our own one-line log per reading
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").strip().lower()
        name = host[1:host.index("]")] if host.startswith("[") and "]" in host else host.split(":")[0]
        return name in ("127.0.0.1", "localhost", "::1")  # blocks DNS-rebinding tricks from web pages

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"ok": False, "error": "forbidden host"})
        if self.path.split("?")[0] == "/health":
            cfg = self.server.cfg
            ready = bool(shutil.which(cfg.claude_cmd)) if cfg.backend == "cli" else bool(os.environ.get("ANTHROPIC_API_KEY"))
            return self._send(200, {"ok": True, "name": "tv-mascot-bridge", "backend": cfg.backend, "backend_ready": ready, "readings": self.server.readings})
        if self.path.split("?")[0] == "/ping":  # like /health but it also checks the token, for the popup's Test button
            given = self.headers.get("X-Bridge-Token") or ""
            if not hmac.compare_digest(given.encode("utf-8"), self.server.token.encode("utf-8")):
                return self._send(401, {"ok": False, "code": "token", "error": "Wrong or missing bridge token."})
            return self._send(200, {"ok": True})
        self._send(404, {"ok": False, "error": "not found"})

    def do_OPTIONS(self):  # no CORS on purpose: web pages must not be able to talk to this
        self._send(403, {"ok": False, "error": "forbidden"})

    def do_POST(self):
        srv = self.server
        if not self._host_ok():
            return self._send(403, {"ok": False, "error": "forbidden host"})
        if self.path.split("?")[0] != "/analyze":
            return self._send(404, {"ok": False, "error": "not found"})
        given = self.headers.get("X-Bridge-Token") or ""
        if not hmac.compare_digest(given.encode("utf-8"), srv.token.encode("utf-8")):
            return self._send(401, {"ok": False, "code": "token", "error": "Wrong or missing bridge token. Paste the token the bridge printed into the extension popup."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return self._send(411, {"ok": False, "error": "send the image as the request body"})
        if length > MAX_BODY_BYTES:
            return self._send(413, {"ok": False, "error": "image too large"})
        image = self.rfile.read(length)
        if not srv.busy.acquire(blocking=False):
            return self._send(409, {"ok": False, "code": "busy", "error": "The bridge is still reading the previous screenshot."})
        try:
            wait = srv.cfg.min_gap - (time.time() - srv.last_done)
            if wait > 0:
                return self._send(429, {"ok": False, "code": "throttled", "error": "Too soon after the last reading; try again in %d s." % (int(wait) + 1)})
            try:
                result, meta = analyze(image, srv.cfg)
            except ReadError as err:
                print("%s  ERROR  %s: %s" % (time.strftime("%H:%M:%S"), err.code, err.message), flush=True)
                return self._send(502, {"ok": False, "code": err.code, "error": err.message})
            except Exception as err:  # never take the server down on one bad reading
                print("%s  ERROR  unexpected: %r" % (time.strftime("%H:%M:%S"), err), flush=True)
                return self._send(500, {"ok": False, "code": "unexpected", "error": "Unexpected bridge error: %s" % err})
            srv.readings += 1
            log_reading(srv.cfg, result, meta)
            return self._send(200, {"ok": True, "result": result, "ts": int(time.time() * 1000), "meta": meta})
        finally:
            srv.last_done = time.time()
            srv.busy.release()


def log_reading(cfg, result, meta):
    print("%s  %-11s %s %s  %s  [%s]  (%.1f s%s)" % (
        time.strftime("%H:%M:%S"), result["state"].upper(), result["ticker"], result["timeframe"], result["pattern"], result["confidence"],
        meta["ms"] / 1000.0, ", " + meta["model"] if meta.get("model") else ""), flush=True)
    print("             " + result["reason"], flush=True)
    if cfg.log:
        with open(cfg.log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(result, time=time.strftime("%Y-%m-%dT%H:%M:%S"), **{k: meta.get(k) for k in ("ms", "model", "backend")})) + "\n")


def load_token(explicit):
    if explicit:
        return explicit
    try:
        with open(TOKEN_FILE, encoding="utf-8") as fh:
            saved = fh.read().strip()
        if len(saved) >= 16:
            return saved
    except OSError:
        pass
    fresh = secrets.token_urlsafe(24)
    try:
        with open(TOKEN_FILE, "w", encoding="utf-8") as fh:
            fh.write(fresh + "\n")
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    return fresh


def main(argv=None):
    ap = argparse.ArgumentParser(description="Brain for the TradingView Pixel Mascot extension (no API key needed).")
    ap.add_argument("image", nargs="?", help="analyse one saved screenshot (PNG/JPEG) and print the JSON")
    ap.add_argument("--image", dest="image_opt", help="same as the positional image argument")
    ap.add_argument("--serve", action="store_true", help="run the local server the extension talks to")
    ap.add_argument("--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1, this computer only)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--token", help="secret the extension must send (default: a random one, saved in %s)" % TOKEN_FILE)
    ap.add_argument("--backend", choices=sorted(BACKENDS), default="cli", help="cli = Claude Code (your subscription, no key); api = Anthropic API key")
    ap.add_argument("--claude-cmd", default="claude", help="name or path of the Claude Code command")
    ap.add_argument("--model", help="model to use (default: whatever your Claude Code uses)")
    ap.add_argument("--effort", help="reasoning effort: low, medium, high ... (default: Claude Code's default)")
    ap.add_argument("--timeout", type=int, default=120, help="seconds to wait for Claude per reading")
    ap.add_argument("--min-gap", type=float, default=5.0, help="refuse a reading that comes sooner than this after the last one")
    ap.add_argument("--log", help="append every reading to this JSONL file")
    cfg = ap.parse_args(argv)

    path = cfg.image_opt or cfg.image
    if path and not cfg.serve:
        try:
            with open(path, "rb") as fh:
                data = fh.read()
            result, meta = analyze(data, cfg)
        except OSError as err:
            print("Could not read %s: %s" % (path, err), file=sys.stderr)
            return 2
        except ReadError as err:
            print("Error (%s): %s" % (err.code, err.message), file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0

    if not cfg.serve:
        ap.print_help()
        return 0
    token = load_token(cfg.token)
    if cfg.host not in ("127.0.0.1", "localhost", "::1"):
        print("Refusing to listen on %s: the bridge must stay on this computer (127.0.0.1)." % cfg.host, file=sys.stderr)
        return 2
    try:
        server = Bridge((cfg.host, cfg.port), Handler, cfg, token)
    except OSError as err:
        print("Could not start on port %d: %s (try --port 8766)" % (cfg.port, err), file=sys.stderr)
        return 2
    ready = shutil.which(cfg.claude_cmd) if cfg.backend == "cli" else os.environ.get("ANTHROPIC_API_KEY")
    print("TradingView mascot bridge is running.")
    print("  address : http://%s:%d" % (cfg.host, cfg.port))
    print("  token   : %s" % token)
    print("  backend : %s%s" % (cfg.backend, "" if ready else "   <-- NOT READY: " + ("Claude Code not found; install it and run `claude` once" if cfg.backend == "cli" else "set ANTHROPIC_API_KEY")))
    print("Paste the token into the extension popup (Python bridge), tick 'Use the Python bridge', press Save. Ctrl+C stops it.\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbridge stopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
