"""Standing duties that actually RUN: every chore an agent shows in the town is a real job here.

Each job reads the repo's real data / state, computes something, and returns one plain-English result line
built only from what it computed. The runner (`jarvis.py duties`) works through the agents in turn and
appends two events per job to trader/duty_events.jsonl:

    {"seq", "ts", "agent", "job", "task", "where", "kind", "phase": "start"}                 job begins
    {"seq", "ts", "agent", "job", "task", "where", "kind", "phase": "done", "ok", "ms", "message", "data"}

`/api/duties` serves that log and the town plays it: the agent walks to the building, works while the job
runs, then says the real result. Every job is READ-ONLY except the journal (it appends to trader/duty_journal.md).
Nothing here trades, starts a bot, touches the kill switch or talks to a broker.
"""
import datetime
import json
import os
import subprocess
import sys
import time
import traceback
import urllib.request

from . import config, status

REPO = os.path.dirname(config.HERE)
TRADER = os.path.join(REPO, "trader")
LOG = os.path.join(TRADER, "duty_events.jsonl")
JOURNAL = os.path.join(TRADER, "duty_journal.md")
HALT = os.path.join(REPO, "runtime", "TRADING_HALTED")
BACKTEST = os.path.join(REPO, "backtest")
PY = sys.executable or "python3"

# candidate A (see docs/mnq-100k-search.md): 45-minute opening-range long break on gap-up days, stop 0.25 ATR, exit 15:55
A = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]
STOP_CAP_PTS = 125.0


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _money(x):
    return ("-$" if x < 0 else "$") + format(abs(x), ",.0f")


# ───────────────────────────── shared heavy state (loaded once per runner process) ─────────────────────────────
class Ctx:
    def __init__(self, cfg=None):
        self.cfg = cfg or config.load()
        self._bt = None

    def bt(self):
        """the 1-minute NQ session matrices + candidate A's trades (numba; first call compiles, later calls are instant)"""
        if self._bt is None:
            if BACKTEST not in sys.path:
                sys.path.insert(0, BACKTEST)
            cwd = os.getcwd()
            os.chdir(REPO)                          # the backtest modules use repo-relative cache paths
            try:
                import numpy as np
                import prop_mffu25 as X
                D, P, arr = X.build()
                tp = X.paths(np.array(A, float), P, arr)
            finally:
                os.chdir(cwd)
            self._bt = dict(np=np, X=X, D=D, P=P, arr=arr, A=tp)
        return self._bt


# ───────────────────────────── the jobs ─────────────────────────────
def j_farm_status(c):
    s = status.summary(c.cfg)
    comps = s.get("components", [])
    down = [x["name"] for x in comps if not x.get("up")]
    msg = "%d of %d farm components up" % (s.get("up", 0), s.get("total", len(comps)))
    if down:
        msg += " (down: %s)" % ", ".join(down)
    msg += "; kill switch %s; brain: %s" % ("ON" if s.get("halted") else "off", s.get("brain"))
    return msg, {"up": s.get("up"), "total": s.get("total"), "down": down}


def j_kill_switch(c):
    if os.path.exists(HALT):
        since = datetime.datetime.fromtimestamp(os.path.getmtime(HALT)).strftime("%b %d %H:%M")
        return "TRADING_HALTED is SET (since %s): nothing may trade" % since, {"halted": True}
    return "TRADING_HALTED is not set: the kill switch is off, bots stay paper", {"halted": False}


def j_desk_log(c):
    path = os.path.join(TRADER, "mnq_events.jsonl")
    if not os.path.exists(path):
        return "no desk log yet (mnq.py desk has never run here)", {}
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    if not rows:
        return "the desk log is empty", {}
    run = rows[-1].get("run"); mine = [r for r in rows if r.get("run") == run]
    last = mine[-1]
    setup = next((r["view"]["setup"]["label"] for r in mine if (r.get("view") or {}).get("setup")), None)
    ticket = next((r["view"]["order"]["status"] for r in reversed(mine) if (r.get("view") or {}).get("order")), None)
    msg = "last desk run %s: %d steps, ended at '%s'" % (str(run).replace("T", " ")[:16], len(mine), last.get("stage"))
    if setup:
        msg += "; setup %s" % setup
    if ticket:
        msg += "; ticket %s" % ticket
    return msg, {"run": run, "steps": len(mine), "stage": last.get("stage"), "ticket": ticket}


def j_live_quote(c):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/NQ=F?interval=1m&range=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (paper-farm duty runner)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        j = json.load(r)
    res = j["chart"]["result"][0]; m = res["meta"]
    px = m.get("regularMarketPrice"); prev = m.get("chartPreviousClose") or m.get("previousClose")
    t = datetime.datetime.fromtimestamp(m.get("regularMarketTime", time.time()))
    chg = (px - prev) / prev * 100 if (px and prev) else None
    msg = "NQ futures %s at %s (delayed quote, Yahoo)" % (format(px, ",.2f"), t.strftime("%b %d %H:%M"))
    if chg is not None:
        msg += ", %+.2f%% vs prior close %s" % (chg, format(prev, ",.2f"))
    return msg, {"price": px, "prev_close": prev, "time": t.isoformat()}


def j_bars_check(c):
    b = c.bt(); np = b["np"]; D = b["D"]
    nv = D["nvalid"]; roll = D["roll"]; days = D["days"]
    full20 = int((nv[-20:] >= 385).sum())
    nr = int(roll[-60:].sum())
    msg = "%s sessions of 1-minute NQ bars, %s to %s; %d of the last 20 sessions are full; %d roll day%s in the last 60" % (
        format(len(days), ","), days[0], days[-1], full20, nr, "" if nr == 1 else "s")
    return msg, {"sessions": int(len(days)), "last": str(days[-1]), "full_last20": full20}


def j_bad_ticks(c):
    b = c.bt(); np = b["np"]; P = b["P"]; D = b["D"]
    H, L, C, O = P["H"][-60:], P["L"][-60:], P["C"][-60:], P["O"][-60:]
    rng = H - L; med = np.nanmedian(rng, axis=1, keepdims=True)
    spikes = int(np.nansum(rng > 12 * np.maximum(med, 0.25)))
    jump = np.abs(O[:, 1:] - C[:, :-1]) / C[:, :-1]
    gaps = int(np.nansum(jump > 0.005))
    worst = float(np.nanmax(rng / np.maximum(med, 0.25)))
    msg = "scanned %s one-minute bars (last 60 sessions): %d bars wider than 12x the day's median, %d minute-to-minute jumps over 0.5%%; widest bar %.1fx median" % (
        format(int(np.isfinite(C).sum()), ","), spikes, gaps, worst)
    return msg, {"spikes": spikes, "jumps": gaps, "worst_x": round(worst, 1)}


def j_a_latest(c):
    b = c.bt(); np = b["np"]; D = b["D"]; P = b["P"]
    has, pnl = b["A"][0], b["A"][1]
    d = len(has) - 1; day = D["days"][d]
    gap = (D["d_open"][d] - D["pc"][d]) / D["pc"][d] * 100
    if has[d]:
        msg = "candidate A on the latest session (%s): fired, gap %+.2f%%, result %s at 1 MNQ" % (day, gap, _money(float(pnl[d])))
    else:
        why = "gap %+.2f%% is not above +0.15%%" % gap if gap <= 0.15 else "gap %+.2f%% qualified but no 5-minute close above the 45-minute high by 14:00" % gap
        msg = "candidate A on the latest session (%s): no trade (%s)" % (day, why)
    last = np.where(has)[0][-1]
    msg += "; last trade %s, %s" % (D["days"][last], _money(float(pnl[last])))
    return msg, {"day": str(day), "fired": bool(has[d]), "gap_pct": round(float(gap), 3)}


VARIANTS = [(30, 5, 0.25), (60, 5, 0.25), (45, 15, 0.25), (45, 5, 0.20), (45, 5, 0.30), (30, 15, 0.25), (60, 15, 0.25), (45, 1, 0.25)]


def j_variant(c):
    b = c.bt(); np = b["np"]; X = b["X"]; P = b["P"]; arr = b["arr"]
    c.vi = (getattr(c, "vi", -1) + 1) % len(VARIANTS); W, TF, sk = VARIANTS[c.vi]
    p = list(A); p[2] = W; p[3] = TF; p[11] = sk
    has, pnl = X.paths(np.array(p, float), P, arr)[:2]
    x = pnl[has]; base = b["A"][1][b["A"][0]]
    pf = x[x > 0].sum() / max(-x[x < 0].sum(), 1e-9)
    msg = "backtested A with a %d-minute range on %d-minute bars, stop %.2f ATR: %d trades, %s, PF %.2f (A itself: %d trades, %s)" % (
        W, TF, sk, len(x), _money(float(x.sum())), pf, len(base), _money(float(base.sum())))
    return msg, {"W": W, "TF": TF, "stop": sk, "trades": int(len(x)), "net": round(float(x.sum()), 2), "pf": round(float(pf), 3)}


def _tests(path, label):
    t0 = time.time()
    r = subprocess.run([PY, path], cwd=REPO, capture_output=True, text=True, timeout=300)
    out = [l.strip() for l in (r.stdout + r.stderr).splitlines() if l.strip() and not set(l.strip()) <= set("-=")]
    ran = next((l for l in out if l.startswith("Ran ")), None)          # unittest: "Ran 13 tests in 9.9s" then "OK" / "FAILED (...)"
    last = out[-1] if out else "no output"
    summary = (ran.split(" in ")[0] + ", " + last) if ran else last
    return r.returncode == 0, "%s: %s (%.0f s)" % (label, summary, time.time() - t0), {"returncode": r.returncode}


def j_setup_tests(c):
    ok, msg, data = _tests(os.path.join(REPO, ".claude", "skills", "mnq-daytrade", "test_setups.py"), "setup evaluator vs the miner")
    if not ok:
        raise RuntimeError(msg)
    return msg, data


def j_rule_tests(c):
    ok, msg, data = _tests(os.path.join(BACKTEST, "test_prop_mffu25.py"), "MFFU 25K account-rule tests")
    if not ok:
        raise RuntimeError(msg)
    return msg, data


def j_control(c, draws=300):
    b = c.bt(); np = b["np"]; P = b["P"]; arr = b["arr"]
    import miner100k as M
    S = len(P["years"]); rng = np.random.default_rng(int(time.time()))
    p = np.tile(np.array(A, float), (draws, 1)); p[:, 14] = 1.0
    SG = np.where(rng.random((draws, S)) < 0.5, -1.0, 1.0)
    R = np.full((draws, S), np.nan); M.run_batch(p, *arr, SG, R)
    usd = np.nansum(R * (A[11] * P["atr"][None, :] * 2.0), axis=1)
    real = float(b["A"][1][b["A"][0]].sum())
    pct = float((usd < real).mean() * 100)
    msg = "random-direction control: %d coin-flip versions of A's trades made %s on average (best %s); A's real %s beats %.1f%% of them" % (
        draws, _money(float(usd.mean())), _money(float(usd.max())), _money(real), pct)
    return msg, {"draws": draws, "ctrl_mean": round(float(usd.mean()), 2), "ctrl_max": round(float(usd.max()), 2), "real": round(real, 2), "beats_pct": round(pct, 1)}


def j_holdout(c):
    b = c.bt(); np = b["np"]; P = b["P"]
    has, pnl = b["A"][0], b["A"][1]; y = P["years"]
    parts = []
    for yr in (2024, 2025, 2026):
        m = has & (y == yr); x = pnl[m]
        parts.append("%d: %d trades %s" % (yr, len(x), _money(float(x.sum()))))
    return "A out of sample - " + "; ".join(parts), {}


def j_account_odds(c):
    b = c.bt(); np = b["np"]; X = b["X"]; D = b["D"]; P = b["P"]
    has, pnl, nb, best, worst = b["A"]; S = len(has); cal = X.cal_days(D)
    pl = np.array(X.PLANS["Rapid 25K (intraday funded)"], float); szp = np.array([0.0, 30.0, 3.0, 1.0])
    rows = []
    for s in range(0, S - 504 + 1, 10):
        r = X.life(s, min(s + 504, S), pl, has, nb, best, worst, pnl, cal, True, True, 109.0, np.ones(S), szp)
        rows.append((r[1], r[6], (r[4] - s) if r[4] >= 0 else -1))
    r = np.array(rows, float); paid = r[:, 2] >= 0
    msg = "priced A on MFFU Rapid 25K (3 MNQ in the eval, 1 funded, %d start dates, 2-year life): paid %.0f%%, paid within a year %.0f%%, median %d weeks to the first payout, net after fees %s per trader" % (
        len(r), 100 * paid.mean(), 100 * ((r[:, 2] >= 0) & (r[:, 2] <= 252)).mean(), np.median(r[paid, 2]) / 5 if paid.any() else -1, _money(float((r[:, 0] - r[:, 1]).mean())))
    return msg, {"starts": len(r), "paid": round(float(paid.mean()), 3)}


def j_stop_cap(c):
    b = c.bt(); P = b["P"]; atr = float(P["atr"][-1])
    raw = A[11] * atr; capped = min(raw, STOP_CAP_PTS)
    msg = "ATR is %s pts: A's 0.25 ATR stop would be %s pts = %s per MNQ; with the 125-pt cap it is %s pts = %s (%s of the $1,000 floor)" % (
        format(atr, ",.0f"), format(raw, ",.0f"), _money(raw * 2), format(capped, ",.0f"), _money(capped * 2), "%.0f%%" % (capped * 2 / 10))
    return msg, {"atr": round(atr, 1), "stop_pts": round(capped, 2)}


def j_dd_floor(c):
    b = c.bt(); np = b["np"]
    has, pnl = b["A"][0], b["A"][1]
    d = np.where(has, pnl, 0.0)[-250:]; eq = np.cumsum(d); dd = float((np.maximum.accumulate(eq) - eq).max())
    msg = "A's worst closed-P&L drawdown over the last 250 sessions at 1 MNQ: %s, %s the $1,000 trailing floor; worst single trade %s" % (
        _money(dd), "INSIDE" if dd < 1000 else "BEYOND", _money(float(d.min())))
    return msg, {"dd": round(dd, 2)}


def _comp(c, name):
    for x in status.summary(c.cfg).get("components", []):
        if x.get("name") == name:
            return x
    return None


def j_crypto_book(c):
    x = _comp(c, "crypto") or {}; d = x.get("data") or {}; r = d.get("risk") or {}
    if not r:
        return "no crypto paper state on disk", {}
    eq, st = r.get("equity"), r.get("start_equity")
    msg = "crypto paper book %s (%s on %s start), floor %s, action '%s', state from %s" % (
        _money(eq), _money(eq - st) if (eq is not None and st) else "?", _money(st), _money(r.get("floor_level") or 0), r.get("action"), str(d.get("updated", "?"))[:16])
    return msg, {"equity": eq}


def j_prop_book(c):
    x = _comp(c, "executor") or {}; d = x.get("data") or {}
    if not d:
        return "no MFFU paper account state on disk", {}
    msg = "%s paper account: balance %s, %d trades, %s payouts, target %s, trailing floor %s (state from %s)" % (
        d.get("plan", "MFFU"), _money(d.get("balance", 0)), d.get("trades", 0), _money(d.get("payouts", 0)),
        _money(d.get("target", 0)), _money(d.get("trailing_floor", 0)), str(d.get("updated", "?"))[:16])
    return msg, {"balance": d.get("balance")}


def j_journal(c):
    rows = []
    if os.path.exists(LOG):
        rows = [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]
    done = [r for r in rows if r.get("phase") == "done"]
    today = datetime.date.today().isoformat()
    td = [r for r in done if str(r.get("ts", "")).startswith(today)]
    os.makedirs(TRADER, exist_ok=True)
    with open(JOURNAL, "a", encoding="utf-8") as fh:
        fh.write("\n## %s\n" % _now())
        for r in td[-12:]:
            fh.write("- **%s** (%s): %s\n" % (r.get("agent"), r.get("task"), r.get("message")))
    return "filed %d of today's %d finished jobs into trader/duty_journal.md (%d failed today)" % (min(12, len(td)), len(td), sum(1 for r in td if not r.get("ok"))), {"today": len(td)}


def j_ticket(c):
    path = os.path.join(TRADER, "mnq_order.json")
    if not os.path.exists(path):
        return "no MNQ ticket on file: the sleigh stays in the tower", {}
    o = json.load(open(path, encoding="utf-8"))
    blocks = o.get("blocks") or []
    n = o.get("contracts")
    msg = "MNQ ticket %s for %s: %s, %s contract%s%s; %s" % (o.get("setup_id") or "", o.get("date"), o.get("status"), n, "" if n == 1 else "s",
                                                         (" - blocked: " + "; ".join(blocks)) if blocks else "", "paper only, nothing routed" if o.get("paper", True) else "NOT PAPER")
    return msg, {"status": o.get("status"), "blocks": blocks}


def j_git(c):
    st = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True, timeout=30).stdout.splitlines()
    br = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=REPO, capture_output=True, text=True, timeout=30).stdout.strip()
    ah = subprocess.run(["git", "rev-list", "--count", "@{u}..HEAD"], cwd=REPO, capture_output=True, text=True, timeout=30)
    ahead = ah.stdout.strip() if ah.returncode == 0 else "?"
    msg = "pre-flight on branch %s: %s, %s commits not pushed" % (br, "working tree clean" if not st else "%d uncommitted changes" % len(st), ahead)
    return msg, {"dirty": len(st), "ahead": ahead}


# agent -> [(job id, what the town shows while it runs, building, work|think, function)]
JOBS = {
    "jarvis": [("farm_status", "reading the farm status board", "hq", "work", j_farm_status),
               ("kill_switch", "checking the TRADING_HALTED kill switch", "hq", "work", j_kill_switch),
               ("desk_log", "reviewing the MNQ desk log", "hq", "think", j_desk_log)],
    "sam": [("live_quote", "fetching the latest NQ futures quote", "archive", "work", j_live_quote),
            ("bars_check", "checking the 1-minute NQ bars", "archive", "work", j_bars_check),
            ("bad_ticks", "scanning the tape for bad ticks", "archive", "work", j_bad_ticks)],
    "max": [("a_latest", "running candidate A on the latest session", "foundry", "work", j_a_latest),
            ("variant", "backtesting a variant of A", "foundry", "work", j_variant),
            ("setup_tests", "re-running the setup evaluator against the miner", "foundry", "work", j_setup_tests)],
    "quinn": [("control", "running the random-direction control on A", "foundry", "work", j_control),
              ("holdout", "checking A's out-of-sample years", "foundry", "think", j_holdout),
              ("account_odds", "pricing A on the MFFU 25K account rules", "foundry", "work", j_account_odds)],
    "iris": [("stop_cap", "checking A's stop against the $250 cap", "hq", "work", j_stop_cap),
             ("dd_floor", "checking A's drawdown against the $1,000 floor", "hq", "think", j_dd_floor),
             ("rule_tests", "re-running the account-rule tests", "hq", "work", j_rule_tests)],
    "mia": [("crypto_book", "updating the crypto paper book", "studio", "work", j_crypto_book),
            ("prop_book", "reading the MFFU paper account", "studio", "work", j_prop_book),
            ("journal", "filing the duty journal", "studio", "think", j_journal)],
    "rudy": [("ticket", "checking the MNQ dispatch ticket", "tower", "work", j_ticket),
             ("git", "pre-flight: is everything committed and pushed?", "tower", "work", j_git),
             ("kill_switch", "re-checking the kill-switch file", "tower", "work", j_kill_switch)],
}
ORDER = ["sam", "max", "quinn", "iris", "jarvis", "mia", "rudy"]


# ───────────────────────────── log ─────────────────────────────
def _append(rec, path=None):
    path = path or LOG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def _trim(path=None, keep=3000, over=6000):
    path = path or LOG
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return
    if len(lines) > over:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines[-keep:]) + "\n")


def run_job(c, agent, job, path=None):
    """run ONE job: log 'start', run it, log 'done' with the real result (or the real error). returns the done record"""
    jid, task, where, kind, fn = job
    base = {"agent": agent, "job": jid, "task": task, "where": where, "kind": kind}
    _append(dict(base, ts=_now(), phase="start"), path)
    t0 = time.time()
    try:
        msg, data = fn(c)
        ok = True
    except Exception as e:  # the failure is the result: say it, don't hide it
        msg, data, ok = "couldn't finish: %s" % (str(e).strip().splitlines() or [type(e).__name__])[-1][:220], {"error": traceback.format_exc(limit=2)[-600:]}, False
    rec = dict(base, ts=_now(), phase="done", ok=ok, ms=int((time.time() - t0) * 1000), message=msg, data=data)
    _append(rec, path)
    return rec


def run(cfg=None, rounds=0, gap=6.0, only=None, path=None, quiet=False):
    """work through the agents in turn, one job each, forever (rounds=0) or for N rounds"""
    c = Ctx(cfg); idx = {k: -1 for k in JOBS}; n = 0
    agents = [a for a in ORDER if not only or a in only]
    while True:
        for a in agents:
            idx[a] = (idx[a] + 1) % len(JOBS[a])
            rec = run_job(c, a, JOBS[a][idx[a]], path)
            if not quiet:
                print("%s %-6s %-48s %5.1fs  %s" % ("ok  " if rec["ok"] else "FAIL", a, rec["task"][:48], rec["ms"] / 1000, rec["message"]), flush=True)
            _trim(path)
            time.sleep(gap)
        n += 1
        if rounds and n >= rounds:
            return


def events(after=0, path=None, limit=200):
    """the duty log for the town: events with seq > after, plus whether a runner is alive (an event in the last 3 minutes)"""
    path = path or LOG
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                if line.strip():
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    r["seq"] = i
                    rows.append(r)
    except OSError:
        pass
    try:
        after = int(after)
    except (TypeError, ValueError):
        after = 0
    if rows and after > rows[-1]["seq"]:
        after = 0                                   # the log was trimmed: start over
    fresh = [r for r in rows if r["seq"] > after][-limit:]
    alive = False
    if rows:
        try:
            last = datetime.datetime.fromisoformat(rows[-1]["ts"])
            alive = (datetime.datetime.now(last.tzinfo) - last).total_seconds() < 180
        except (ValueError, KeyError):
            pass
    return {"events": fresh, "last": rows[-1]["seq"] if rows else 0, "alive": alive}
