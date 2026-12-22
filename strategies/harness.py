"""One test for every strategy. A port is strategies/ports/<name>.py with:
    TRIALS = 1            # versions of it that were tried (more tries -> higher bar)
    def trades(df): ...   # df: 1-minute NQ OHLCV, New York time -> list of dict(t_in, t_out, side, pts, risk)
pts must already include costs (FEE, SLIP). run(...) below fills orders the conservative way for bar strategies.
    python3 strategies/harness.py <name> [<name> ...]     tests ports (in parallel) and updates registry.json + RESULTS.md
and the app's copy (commit trade-desk/engine/strategies.json too, so the dashboard shows it)"""
import importlib.util, json, math, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "..", "data", "NQ_1m.parquet")
REG = os.path.join(HERE, "registry.json"); FEE, SLIP, PRIOR = 0.9, 0.5, 6480    # PRIOR: versions already tried on this data


FRESH = os.path.join(HERE, "..", "data", "NQ_1m_2010_2017.parquet")


def load_fresh():
    """June 2010 - Nov 2017: bought after the 9 years were used, so nothing was picked on it. Prices are multiplied by a
    fixed factor (median 20,000, today's scale) so point-based rules, fees and slippage weigh what they do now."""
    d = pd.read_parquet(FRESH)[["open", "high", "low", "close", "volume"]]; d.index = d.index.tz_convert("America/New_York")
    k = 20000 / d.close.median()
    for c in ("open", "high", "low", "close"): d[c] = d[c] * k
    return d


def load():
    if not os.path.exists(DATA): sys.exit("data/NQ_1m.parquet is missing. Do NOT buy it again: ask the user.")
    d = pd.read_parquet(DATA)[["open", "high", "low", "close", "volume"]]; d.index = d.index.tz_convert("America/New_York")
    return d


def bars(df, minutes, rth=False):
    if rth:
        m = df.index.hour * 60 + df.index.minute; df = df[(m >= 570) & (m < 960)]
    return df.resample("%dmin" % minutes).agg(dict(open="first", high="max", low="min", close="last", volume="sum")).dropna()


def run(b, side, stop, target, flat=None, max_day=99, max_bars=None):
    """Signals known at the close of bar i -> fill at the next open. side: 1/-1/0; stop/target: prices per signal bar.
    Stop before target inside one bar, gaps fill at the open. flat: 'HH:MM' to be out by."""
    O, H, L, C = (b[c].values for c in ("open", "high", "low", "close")); T = b.index; step = T.to_series().diff().median()
    hm = (T.hour * 60 + T.minute).values; day = T.normalize().asi8; fl = None if flat is None else int(flat[:2]) * 60 + int(flat[3:]); w = int(step.total_seconds() // 60)
    side, stop, target = (np.asarray(x, float) for x in (side, stop, target)); out, pos, cnt, cd = [], None, 0, None
    for i in range(1, len(b)):
        if day[i] != cd: cd, cnt = day[i], 0
        if pos is None:
            s = side[i - 1]
            if s and np.isfinite(stop[i - 1]) and cnt < max_day and not (fl is not None and hm[i] + w >= fl):
                e = O[i] + SLIP * s; r = (e - stop[i - 1]) * s
                if r > 0: pos = dict(t_in=T[i], side=int(s), e=e, st=stop[i - 1], tg=target[i - 1], risk=r, n=0); cnt += 1
        if pos is None: continue
        s, x = pos["side"], None; pos["n"] += 1
        if (L[i] <= pos["st"]) if s == 1 else (H[i] >= pos["st"]): x = (min(O[i], pos["st"]) if s == 1 else max(O[i], pos["st"])) - SLIP * s
        elif np.isfinite(pos["tg"]) and ((H[i] >= pos["tg"]) if s == 1 else (L[i] <= pos["tg"])): x = pos["tg"]
        elif (fl is not None and hm[i] < fl <= hm[i] + w) or (max_bars and pos["n"] >= max_bars): x = C[i] - SLIP * s
        if x is not None: out.append(dict(t_in=pos["t_in"], t_out=T[i], side=s, pts=(x - pos["e"]) * s - FEE, risk=pos["risk"])); pos = None
    return out


def st(x):
    x = np.asarray(x, float); n = len(x)
    if n < 3 or x.std(ddof=1) == 0: return dict(n=n, avg=float(x.mean()) if n else 0.0, t=0.0)
    return dict(n=n, avg=round(float(x.mean()), 2), t=round(float(x.mean() / (x.std(ddof=1) / math.sqrt(n))), 2))


def port(name):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, "ports", name + ".py")); m = importlib.util.module_from_spec(sp); sys.path.insert(0, HERE); sp.loader.exec_module(m)
    return m


def test(name):
    try:
        m, df = port(name), load(); T = pd.DataFrame(m.trades(df))
        if len(T) < 30: return dict(name=name, verdict="CAN'T TEST", why="only %d trades in 9 years" % len(T))
        T = T.sort_values("t_in"); key = lambda X: [(str(a), int(s), round(float(p), 4)) for a, s, p in zip(X.t_in, X.side, X.pts)]
        for q in (0.35, 0.7):                                   # look-ahead check
            cut = df.index[int(len(df) * q)]; early = pd.DataFrame(m.trades(df[df.index < cut])); lim = cut - pd.Timedelta(days=3)
            E = early[early.t_out < lim] if len(early) else early; F = T[T.t_out < lim]
            if (key(E.sort_values("t_in")) if len(E) else []) != key(F): return dict(name=name, verdict="CAN'T TEST", why="it uses future data: earlier trades change when later data is removed")
        t0, t1 = df.index[0], df.index[-1]; a, b = t0 + (t1 - t0) * 0.6, t0 + (t1 - t0) * 0.8
        p = [st(T[T.t_in < a].pts), st(T[(T.t_in >= a) & (T.t_in < b)].pts), st(T[T.t_in >= b].pts)]
        eq = np.r_[0, (T.pts * 2).cumsum()]; yr = T.groupby([x.year for x in T.t_in]).pts.sum() * 2
        fr = pd.DataFrame(m.trades(load_fresh())) if os.path.exists(FRESH) else pd.DataFrame()
        fresh = st(fr.pts) if len(fr) >= 30 else None
        if fresh:
            fy = fr.groupby([x.year for x in fr.t_in]).pts.mean(); fresh.update(years="%d/%d" % ((fy > 0).sum(), len(fy)), win=round(100 * float((fr.pts > 0).mean())), R=round(float((fr.pts / fr.risk).mean()), 3))
        return dict(name=name, fresh=fresh, trials=int(getattr(m, "TRIALS", 1)), all=st(T.pts), periods=p, win=round(100 * float((T.pts > 0).mean())), usd=round(float(eq[-1])),
                    dd=round(float((np.maximum.accumulate(eq) - eq).max())), years="%d/%d" % ((yr > 0).sum(), len(yr)), by_year={str(k): round(v) for k, v in yr.items()}, stop=round(float(T.risk.median()), 1))
    except Exception as ex: return dict(name=name, verdict="CAN'T TEST", why="%s: %s" % (type(ex).__name__, ex))


def judge(reg):
    """The bar depends on everything tried so far, so every verdict is refreshed each time."""
    n = PRIOR + sum(r.get("trials", 1) for r in reg.values()); bar = math.sqrt(2 * math.log(n))
    for r in reg.values():
        if "all" not in r: continue
        a, b, c = r["periods"]; f = r.get("fresh") or dict(avg=0.0, t=0.0)
        r["bar"] = round(bar, 2)
        r["verdict"] = "PASSED" if r["all"]["t"] >= bar and b["t"] >= 1 and c["t"] >= 1 and f["t"] >= 1 else "WATCH" if min(a["avg"], b["avg"], c["avg"], f["avg"]) > 0 and r["all"]["t"] >= 1.5 else "FAILED"
    return bar, n


def report(reg):
    bar, n = judge(reg); order = {"PASSED": 0, "WATCH": 1, "FAILED": 2}
    L = ["# Strategy results", "", "NQ, 9 years, 1 MNQ, fees and slippage included. %d versions have been tried on this data, so passing takes t >= %.2f." % (n, bar), "",
         "| Strategy | Verdict | Trades | Win | Profit | Worst drawdown | Winning years | t | First 60% / next 20% / last 20% (pts per trade) | 2010-2017, never used to pick (pts per trade) |", "|---|---|---|---|---|---|---|---|---|---|"]
    ok = sorted((r for r in reg.values() if "all" in r), key=lambda r: (order[r["verdict"]], -r["all"]["t"])); m = lambda v: ("-" if v < 0 else "+") + "${:,}".format(abs(v))
    for r in ok: L.append("| %s | **%s** | %d | %d%% | %s | $%s | %s | %.2f | %s |" % (r["name"], r["verdict"], r["all"]["n"], r["win"], m(r["usd"]), "{:,}".format(r["dd"]), r["years"], r["all"]["t"], " / ".join("%+.1f" % p["avg"] for p in r["periods"]) + (" | %+.1f (t %.2f, %d trades, %s years)" % (r["fresh"]["avg"], r["fresh"]["t"], r["fresh"]["n"], r["fresh"]["years"]) if r.get("fresh") else " | too few trades")))
    bad = [r for r in reg.values() if "all" not in r]
    if bad: L += ["", "## Couldn't test", ""] + ["- **%s**: %s" % (r["name"], r["why"]) for r in bad]
    open(os.path.join(HERE, "RESULTS.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    reg = json.load(open(REG)) if os.path.exists(REG) else {}
    with ProcessPoolExecutor(min(3, len(sys.argv) - 1)) as ex:
        for r in ex.map(test, sys.argv[1:]): r["tested"] = pd.Timestamp.now().strftime("%Y-%m-%d"); reg[r["name"]] = r
    report(reg); json.dump(reg, open(REG, "w"), indent=1)
    json.dump(reg, open(os.path.join(HERE, "..", "trade-desk", "engine", "strategies.json"), "w"), indent=1)      # the app's dashboard list
    print(open(os.path.join(HERE, "RESULTS.md")).read())
