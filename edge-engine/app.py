"""Edge Engine: local app. Run `python app.py`, then open http://127.0.0.1:8765 (opens itself)."""
import json, os, sys, threading, time, webbrowser, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES = getattr(sys, "_MEIPASS", HERE)   # bundled read-only files (ui, engine source)
os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(HERE, ".numba_cache"))
sys.path.insert(0, RES)
import numpy as np
from engine import data as D, search, prop, nulltests, paper, sim

S = dict(ver=0, prog=[], curves=[], state="idle", log=[], report=None, trials=0, gen=0, gens=0, started=0, error=None, data_info=None, cfg={})
PAPER = {}
LOCK = threading.Lock(); STOP = threading.Event(); DATA = {}

def log(*a):
    with LOCK: S["log"].append(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)); S["log"] = S["log"][-400:]

def clean(o):
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.ndarray): return clean(o.tolist())
    return o

def ledger_path():
    return os.path.join(HERE, "ledger_v2_fee%g_slip%g.jsonl" % (sim.FEE, sim.SLIP))

def get_paper():
    if "p" not in PAPER:
        led = search.Ledger(ledger_path())
        PAPER["p"] = paper.Paper(led.rows, os.path.join(HERE, "paper_state.json"), risk_dollars=250)
    return PAPER["p"]

def find_data():
    for p in (os.path.join(HERE, "data", "NQ_1m.parquet"), os.path.join(HERE, "data", "NQ_1m.csv")):
        if os.path.exists(p): return p
def find_flow():
    p = os.path.join(HERE, "data", "orderflow_nyopen_5m_NQ_signed.csv")
    return p if os.path.exists(p) else None

def load(path=None):
    path = path or find_data()
    if not path: raise RuntimeError("No data. Put NQ 1-minute bars in edge-engine/data/NQ_1m.parquet (or .csv).")
    d = D.load_sessions(path, find_flow(), log)
    a, b = D.split_bounds(len(d["days"]))
    DATA["d"] = d
    S["data_info"] = dict(path=os.path.basename(path), sessions=len(d["days"]), first=str(d["days"][0])[:10], last=str(d["days"][-1])[:10],
                          train_end=str(d["days"][a-1])[:10], validate_end=str(d["days"][b-1])[:10],
                          flow_sessions=int(np.isfinite(d["FL"]).any(axis=1).sum()))
    return d

def work(mode, gens, pop, seed, risk, fee_usd, slip_ticks):
    try:
        sim.FEE = fee_usd / prop.RULES['usd_per_pt']; sim.SLIP = slip_ticks * 0.25; PAPER.pop('p', None)
        S["ver"] += 1; S.update(state="running", prog=[], error=None, report=None, curves=[], started=time.time(), gens=gens, gen=0)
        d = DATA.get("d") or load()
        led = ledger_path()
        if mode == "calibrate":
            log("Calibrating: planted edge must be found, shuffled data must show nothing")
            res = []
            for nm, dd in (("planted edge", nulltests.planted_data(seed=1)), ("shuffled real bars", nulltests.null_data(d, seed=seed))):
                e = search.Engine(dd, ledger_path=None, seed=seed, risk_dollars=risk, log=lambda *_: None)
                e.search(generations=20, pop=60); r = e.gauntlet()
                res.append(dict(name=nm, verdict=r["verdict"], survivors=len(r["survivors"]), trials=r["trials"]))
                log(nm, "->", r["verdict"], len(r["survivors"]), "survivors")
            with LOCK: S["report"] = dict(calibration=res); S["ver"] += 1
        else:
            e = search.Engine(d, ledger_path=led, seed=seed, risk_dollars=risk, log=log)
            orig = e.log
            def prog(*a):
                orig(*a)
                with LOCK: S["trials"] = e.led.trials
            e.log = prog
            for g in range(gens):
                if STOP.is_set(): log("stopped by user"); break
                e.search(generations=1, pop=pop); S["gen"] = g + 1; S["trials"] = e.led.trials
                ts = [r["t_tr"] for r in e.led.rows if r.get("n_tr", 0) >= search.MIN_TRAIN_TRADES]
                S["prog"].append(max(ts) if ts else 0.0)
            log("Running the gauntlet (validation, sealed holdout, prop-account simulation)...")
            r = e.gauntlet(); r["risk_dollars"] = risk
            r["costs"] = dict(fee_usd=fee_usd, slip_ticks=slip_ticks)
            curves = []
            for f in (r["survivors"] + r["finalists"])[:3]:
                pnl, day, _, _ = search.sim.run(e.d, search.to_params(f["g"], e.max_risk))
                eq = np.cumsum((pnl - e.bias(f["g"])) * prop.RULES["usd_per_pt"])
                step = max(1, len(eq) // 300)
                curves.append(dict(desc=f["desc"], eq=eq[::step], dates=[str(e.d["days"][i])[:10] for i in day[::step]],
                                   b1=int((day < e.a).sum() // step), b2=int((day < e.b).sum() // step)))
            S["curves"] = clean(curves); S["ver"] += 1
            with LOCK: S["report"] = clean(r); S["ver"] += 1
            log("VERDICT:", r["verdict"], "| trials", r["trials"])
        S["state"] = "done"
    except Exception as ex:
        S["state"] = "error"; S["error"] = str(ex); log(traceback.format_exc())

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, ct="application/json", code=200):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith("/api/status"):
            S["last_poll"] = time.time()
            cv = self.path.split("v=")[1] if "v=" in self.path else ""
            pp = get_paper() if os.path.exists(ledger_path()) or "p" in PAPER else None
            if pp is None: pps = dict(running=False, status="Run a search first: paper trading needs a strategy.", strategy=None, acct=paper.account([]))
            else: pps = pp.s
            with LOCK:
                heavy = str(S["ver"]) != cv
                self.send(json.dumps(clean(dict({k: v for k, v in S.items() if heavy or k not in ("report", "curves")}, paper=pps, ver=S["ver"], heavy=heavy, rules=prop.RULES, elapsed=time.time()-S["started"] if S["started"] else 0))))
        elif self.path == "/": self.send(open(os.path.join(RES, "ui", "index.html"), "rb").read(), "text/html")
        else: self.send("{}", code=404)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); q = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/api/start":
            if S["state"] == "running": return self.send(json.dumps(dict(ok=False, msg="already running")))
            STOP.clear(); S["log"] = []
            threading.Thread(target=work, daemon=True, args=(q.get("mode", "search"), int(q.get("gens", 40)), int(q.get("pop", 120)), int(q.get("seed", 7)), float(q.get("risk", 250)), float(q.get("fee", 1.80)), float(q.get("slip", 2)))).start()
            self.send(json.dumps(dict(ok=True)))
        elif self.path in ("/api/paper/start", "/api/paper/stop", "/api/paper/reset", "/api/paper/replay"):
            pp = get_paper(); PAPER.pop("p", None) if (self.path.endswith("start") and not pp.s["running"]) else None
            pp = get_paper(); getattr(pp, self.path.split("/")[-1])(); self.send(json.dumps(dict(ok=True)))
        elif self.path == "/api/stop": STOP.set(); self.send(json.dumps(dict(ok=True)))
        elif self.path == "/api/load":
            try: load(q.get("path") or None); self.send(json.dumps(dict(ok=True)))
            except Exception as ex: self.send(json.dumps(dict(ok=False, msg=str(ex))))
        else: self.send("{}", code=404)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    try: load()
    except Exception as ex: S["error"] = str(ex)
    def warm():                                           # compile the simulator now so the first click is instant
        try:
            n = np.full((2, 78), 100.0); sim.run(dict(O=n, H=n + 1, L=n - 1, C=n, FL=np.full((2, 78), np.nan), trend=np.zeros(2)), [4, 3, 2, 0, 0, 6, 0, 77, 0, 0, 3, 0, 0, 100])
        except Exception: pass
    threading.Thread(target=warm, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = "http://127.0.0.1:%d" % port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if os.environ.get("NO_BROWSER"):
        while True: time.sleep(3600)
    try:
        import webview
        webview.create_window("Edge Engine", url, width=1280, height=880, min_size=(900, 600))
        webview.start()                                   # blocks until the window is closed
    except Exception as ex:
        with open(os.path.join(HERE, "edge-engine-error.log"), "a") as f: f.write(traceback.format_exc())
        opened = False
        for exe in ("msedge", "chrome", "brave"):                 # app-style window: no tabs, no address bar
            try:
                import subprocess
                subprocess.Popen('start "" %s --app=%s' % (exe, url), shell=True); opened = True; break
            except Exception: pass
        if not opened: webbrowser.open(url)
        while True:                                               # quit when the window is closed (page stops polling)
            time.sleep(5)
            if S.get("last_poll") and time.time() - S["last_poll"] > 30: os._exit(0)
