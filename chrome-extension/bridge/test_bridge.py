#!/usr/bin/env python3
"""Tests for chart_bridge.py. No network and no Claude usage: `claude` is replaced by fake_claude.py.   python chart_bridge/test_bridge.py"""
import base64, http.client, json, os, socket, stat, subprocess, sys, tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import chart_bridge as B

FAKE = os.path.join(HERE, "fake_claude.py")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff" + b"\x00" * 64


class Cfg:
    backend = "cli"; claude_cmd = FAKE; model = None; effort = None; timeout = 20; min_gap = 0.0; log = None


def with_env(**env):
    class Ctx:
        def __enter__(self):
            self.old = {k: os.environ.get(k) for k in env}
            os.environ.update({k: str(v) for k, v in env.items()})
        def __exit__(self, *a):
            for k, v in self.old.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v
    return Ctx()


class ParseTests(unittest.TestCase):
    def test_extract_json_variants(self):
        self.assertEqual(B.extract_json('{"a":1}'), {"a": 1})
        self.assertEqual(B.extract_json('Sure!\n```json\n{"a":{"b":2}}\n```\nbye'), {"a": {"b": 2}})
        self.assertEqual(B.extract_json('x {"r":"a } b { c","n":1} y'), {"r": "a } b { c", "n": 1})   # braces inside a string
        with self.assertRaises(B.ReadError) as c: B.extract_json("no json here")
        self.assertEqual(c.exception.code, "parse")
        with self.assertRaises(B.ReadError): B.extract_json('{"a": 1')
        with self.assertRaises(B.ReadError): B.extract_json('{"a": }')

    def good(self, **kw):
        d = {"state": "alert", "ticker": "NQ1!", "timeframe": "5m", "pattern": "Sweep", "x_pct": 40, "y_pct": 55, "confidence": "high", "reason": "ok reason"}
        d.update(kw); return d

    def test_normalize_rules_match_the_extension(self):
        n = B.normalize(self.good())
        self.assertEqual((n["state"], n["x_pct"], n["y_pct"], n["confidence"]), ("alert", 40.0, 55.0, "high"))
        f = B.normalize(self.good(x_pct=0.4, y_pct=0.55)); self.assertEqual((f["x_pct"], f["y_pct"]), (40.0, 55.0))        # fractions
        c = B.normalize(self.good(x_pct=140, y_pct=-20)); self.assertEqual((c["x_pct"], c["y_pct"]), (100.0, 0.0))          # clamp
        nc = B.normalize({"state": "alert", "pattern": "Sweep", "confidence": "high", "reason": "x"})                      # no coordinates
        self.assertEqual(nc["state"], "watching"); self.assertIn("no usable coordinates", nc["reason"])
        long = " ".join("w%d" % i for i in range(30)); self.assertEqual(len(B.normalize(self.good(reason=long))["reason"].split()), 18)
        self.assertEqual(B.normalize(self.good(confidence="certain"))["confidence"], "low")
        w = B.normalize({"state": "WATCHING"}); self.assertEqual((w["state"], w["x_pct"], w["y_pct"], w["ticker"], w["pattern"]), ("watching", 50.0, 50.0, "unknown", "No setup"))
        with self.assertRaises(B.ReadError): B.normalize(self.good(state="buy"))
        with self.assertRaises(B.ReadError): B.normalize([1, 2])
        self.assertEqual(B.normalize(self.good(x_pct="abc", y_pct=None))["state"], "watching")

    def test_image_type(self):
        self.assertEqual(B.image_type(PNG), "image/png"); self.assertEqual(B.image_type(JPG), "image/jpeg")
        with self.assertRaises(B.ReadError): B.image_type(b"GIF89a....")

    def test_prompt_is_identical_to_the_extensions(self):
        js = os.path.join(HERE, "..", "tv-mascot", "background.js")
        code = ("const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');const a=s.indexOf('const SYSTEM_PROMPT = [');"
                "const b=s.indexOf('].join(\"\\\\n\");',a);const arr=eval(s.slice(a+'const SYSTEM_PROMPT = '.length,b+1));"
                "const u=/const USER_PROMPT = (\".*?\");/.exec(s)[1];process.stdout.write(JSON.stringify({sys:arr.join('\\n'),user:JSON.parse(u)}));")
        out = subprocess.run(["node", "-e", code, js], capture_output=True, text=True)
        if out.returncode != 0: self.skipTest("node not available")
        d = json.loads(out.stdout)
        self.assertEqual(B.SYSTEM_PROMPT, d["sys"]); self.assertEqual(B.USER_PROMPT, d["user"])


class CliBackendTests(unittest.TestCase):
    def run_cli(self, mode, image=PNG, timeout=20, **env):
        cfg = Cfg(); cfg.timeout = timeout
        with with_env(FAKE_MODE=mode, **env):
            return B.analyze(image, cfg)

    def test_success_and_what_is_sent(self):
        log = tempfile.mktemp()
        result, meta = self.run_cli("ok", FAKE_LOG=log)
        self.assertEqual(result["state"], "alert"); self.assertEqual(meta["model"], "fake-model-1"); self.assertEqual(meta["backend"], "cli")
        rec = json.loads(open(log).read().splitlines()[0])
        self.assertTrue(rec["ok_input"]); self.assertEqual(rec["media_type"], "image/png"); self.assertTrue(rec["text_has_rules"])
        a = rec["argv"]
        for flag in ("-p", "--no-session-persistence", "--verbose"): self.assertIn(flag, a)
        self.assertEqual(a[a.index("--tools") + 1], "")                               # no tools at all
        self.assertEqual(a[a.index("--input-format") + 1], "stream-json"); self.assertEqual(a[a.index("--output-format") + 1], "stream-json")
        self.assertNotIn("--model", a)
        self.assertFalse(os.path.exists(rec["cwd"]), "the empty working folder is removed afterwards")
        os.remove(log)

    def test_model_and_effort_are_passed_on(self):
        log = tempfile.mktemp(); cfg = Cfg(); cfg.model = "claude-sonnet-5-5"; cfg.effort = "medium"
        with with_env(FAKE_MODE="ok", FAKE_LOG=log): B.analyze(JPG, cfg)
        rec = json.loads(open(log).read().splitlines()[0]); a = rec["argv"]
        self.assertEqual((a[a.index("--model") + 1], a[a.index("--effort") + 1], rec["media_type"]), ("claude-sonnet-5-5", "medium", "image/jpeg")); os.remove(log)

    def test_reply_shapes(self):
        self.assertEqual(self.run_cli("fenced")[0]["state"], "alert")
        r = self.run_cli("fraction")[0]; self.assertEqual((r["x_pct"], r["y_pct"]), (40.0, 55.0))
        with self.assertRaises(B.ReadError) as c: self.run_cli("prose"); self.assertEqual(c.exception.code, "parse")
        with self.assertRaises(B.ReadError): self.run_cli("badstate")

    def test_failures_are_explained(self):
        with self.assertRaises(B.ReadError) as c: self.run_cli("iserror")
        self.assertEqual(c.exception.code, "cli"); self.assertIn("sign in", c.exception.message)                 # login problem -> hint
        with self.assertRaises(B.ReadError) as c: self.run_cli("noresult")
        self.assertEqual(c.exception.code, "cli")
        t0 = time.time()
        with self.assertRaises(B.ReadError) as c: self.run_cli("sleep", timeout=1, FAKE_SLEEP=5)
        self.assertEqual(c.exception.code, "timeout"); self.assertLess(time.time() - t0, 4)
        cfg = Cfg(); cfg.claude_cmd = "definitely-not-installed-claude"
        with self.assertRaises(B.ReadError) as c: B.analyze(PNG, cfg)
        self.assertEqual(c.exception.code, "no_cli"); self.assertIn("npm install", c.exception.message)
        with self.assertRaises(B.ReadError) as c: self.run_cli("ok", image=b"not an image")
        self.assertEqual(c.exception.code, "image")

    def test_api_backend_needs_a_key(self):
        cfg = Cfg(); cfg.backend = "api"
        old = os.environ.pop("ANTHROPIC_API_KEY", None)
        try:
            with self.assertRaises(B.ReadError) as c: B.analyze(PNG, cfg)
            self.assertEqual(c.exception.code, "no_key")
        finally:
            if old: os.environ["ANTHROPIC_API_KEY"] = old


class ServerTests(unittest.TestCase):
    TOKEN = "t" * 32

    @classmethod
    def setUpClass(cls):
        cls.cfg = Cfg(); cls.cfg.min_gap = 0.0
        cls.srv = B.Bridge(("127.0.0.1", 0), B.Handler, cls.cfg, cls.TOKEN)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def req(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = dict(headers or {})
        if host: h["Host"] = host
        c.request(method, path, body=body, headers=h)
        r = c.getresponse(); data = json.loads(r.read().decode() or "{}"); c.close()
        return r.status, data

    def analyze(self, body=PNG, token=None, **kw):
        return self.req("POST", "/analyze", body, {"X-Bridge-Token": token if token is not None else self.TOKEN, "Content-Type": "image/png"}, **kw)

    def test_health_and_ping(self):
        s, d = self.req("GET", "/health"); self.assertEqual((s, d["ok"], d["backend"]), (200, True, "cli")); self.assertTrue(d["backend_ready"])
        self.assertEqual(self.req("GET", "/ping", headers={"X-Bridge-Token": self.TOKEN})[0], 200)
        self.assertEqual(self.req("GET", "/ping", headers={"X-Bridge-Token": "nope"})[0], 401)
        self.assertEqual(self.req("GET", "/ping")[0], 401)
        self.assertEqual(self.req("GET", "/nothing")[0], 404)

    def test_token_is_required(self):
        self.assertEqual(self.analyze(token="wrong")[0], 401)
        self.assertEqual(self.req("POST", "/analyze", PNG)[0], 401)
        s, d = self.analyze(token="")
        self.assertEqual(s, 401); self.assertEqual(d["code"], "token")

    def test_foreign_host_is_refused(self):
        for h in ("evil.example.com", "127.0.0.1.evil.com", "attacker.test:8765"):
            self.assertEqual(self.analyze(host=h)[0], 403, h)
            self.assertEqual(self.req("GET", "/health", host=h)[0], 403, h)
        self.assertEqual(self.analyze(host="localhost:%d" % self.port)[0], 200)

    def test_no_cors_so_web_pages_cannot_call_it(self):
        s, d = self.req("OPTIONS", "/analyze", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
        self.assertEqual(s, 403)
        c = http.client.HTTPConnection("127.0.0.1", self.port); c.request("GET", "/health"); r = c.getresponse(); r.read()
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin")); c.close()

    def test_success_and_errors_leave_the_server_running(self):
        with with_env(FAKE_MODE="ok"):
            s, d = self.analyze(); self.assertEqual(s, 200); self.assertTrue(d["ok"]); self.assertEqual(d["result"]["pattern"], "Sell-side Liquidity Sweep + Bullish FVG")
            self.assertGreater(d["ts"], 0); self.assertEqual(d["meta"]["backend"], "cli")
        with with_env(FAKE_MODE="prose"):
            s, d = self.analyze(); self.assertEqual((s, d["ok"], d["code"]), (502, False, "parse"))
        with with_env(FAKE_MODE="iserror"):
            s, d = self.analyze(); self.assertEqual((s, d["code"]), (502, "cli"))
        s, d = self.analyze(body=b"not an image"); self.assertEqual((s, d["code"]), (502, "image"))
        with with_env(FAKE_MODE="ok"):
            self.assertEqual(self.analyze()[0], 200)                                                    # still alive

    def test_body_limits(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(("POST /analyze HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Bridge-Token: %s\r\nContent-Length: %d\r\n\r\n" % (self.TOKEN, B.MAX_BODY_BYTES + 1)).encode())
        self.assertIn(b" 413 ", s.recv(200)); s.close()
        self.assertEqual(self.req("POST", "/analyze", b"", {"X-Bridge-Token": self.TOKEN})[0], 411)

    def test_only_one_reading_at_a_time(self):
        out = {}
        def slow():
            with with_env(FAKE_MODE="sleep", FAKE_SLEEP=1.5): out["first"] = self.analyze()
        t = threading.Thread(target=slow); t.start(); time.sleep(0.5)
        s, d = self.analyze(); t.join()
        self.assertEqual((s, d["code"]), (409, "busy")); self.assertEqual(out["first"][0], 200)

    def test_min_gap_protects_the_plan(self):
        cfg = Cfg(); cfg.min_gap = 30.0
        srv = B.Bridge(("127.0.0.1", 0), B.Handler, cfg, self.TOKEN); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def post():
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=20); c.request("POST", "/analyze", PNG, {"X-Bridge-Token": self.TOKEN}); r = c.getresponse(); d = json.loads(r.read()); c.close(); return r.status, d
            with with_env(FAKE_MODE="ok"):
                srv.last_done = time.time() - 100; self.assertEqual(post()[0], 200)
                s, d = post(); self.assertEqual((s, d["code"]), (429, "throttled"))
        finally:
            srv.shutdown(); srv.server_close()

    def test_readings_are_logged(self):
        path = tempfile.mktemp(); cfg = Cfg(); cfg.log = path
        with with_env(FAKE_MODE="ok"):
            r, m = B.analyze(PNG, cfg); B.log_reading(cfg, r, m)
        row = json.loads(open(path).read().splitlines()[0]); self.assertEqual((row["state"], row["backend"]), ("alert", "cli")); os.remove(path)


class MainTests(unittest.TestCase):
    def run_main(self, *args, **env):
        e = dict(os.environ, **{k: str(v) for k, v in env.items()})
        return subprocess.run([sys.executable, os.path.join(HERE, "chart_bridge.py")] + list(args), capture_output=True, text=True, env=e, timeout=60)

    def test_one_shot_image(self):
        p = tempfile.mktemp(suffix=".png"); open(p, "wb").write(PNG)
        r = self.run_main("--image", p, "--claude-cmd", FAKE, FAKE_MODE="ok")
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(json.loads(r.stdout)["state"], "alert")
        r = self.run_main(p, "--claude-cmd", FAKE, FAKE_MODE="prose"); self.assertEqual(r.returncode, 1); self.assertIn("parse", r.stderr)
        r = self.run_main("/no/such/file.png"); self.assertEqual(r.returncode, 2)
        os.remove(p)

    def test_refuses_to_listen_on_the_network(self):
        r = self.run_main("--serve", "--host", "0.0.0.0"); self.assertEqual(r.returncode, 2); self.assertIn("127.0.0.1", r.stderr)

    def test_token_is_created_once_and_kept_private(self):
        old = B.TOKEN_FILE; B.TOKEN_FILE = tempfile.mktemp()
        try:
            a = B.load_token(None); b = B.load_token(None)
            self.assertEqual(a, b); self.assertGreaterEqual(len(a), 24); self.assertEqual(B.load_token("given"), "given")
            if os.name == "posix": self.assertEqual(stat.S_IMODE(os.stat(B.TOKEN_FILE).st_mode), 0o600)
        finally:
            if os.path.exists(B.TOKEN_FILE): os.remove(B.TOKEN_FILE)
            B.TOKEN_FILE = old


if __name__ == "__main__":
    unittest.main(verbosity=1)
