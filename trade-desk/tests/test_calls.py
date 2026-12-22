"""The mascot's calls (written once, no look-ahead, followed honestly) and the leader account / removable copies."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd
from engine import calls, ote, bots
NY = "America/New_York"; T = lambda s: pd.Timestamp(s, tz=NY); M = pd.Timedelta(minutes=1)

# ---- one call: the first look only starts the clock; stop first when a candle touches both; costs taken off
def candles(start, rows, m=1): return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.date_range(T(start), periods=len(rows), freq="%dmin" % m)).astype(float)
p = os.path.join(tempfile.mkdtemp(), "c.json"); C = calls.Calls(p); S = lambda at, side=1, e=100., s=90., t=115.: dict(strat="zone", side=side, entry=e, stop=s, target=t, at=T(at))
assert C.update("NAS100", "zone", [S("2026-12-01 10:00")], T("2026-12-01 10:00"), T("2026-12-01 10:00")) == []                    # old news at first start
assert len(C.update("NAS100", "zone", [S("2026-12-01 10:00"), S("2026-12-01 10:05")], T("2026-12-01 10:05"), T("2026-12-01 10:06"))) == 1
assert C.update("NAS100", "zone", [S("2026-12-01 10:05"), S("2026-12-01 10:06")], T("2026-12-01 10:06"), T("2026-12-01 10:06")) == []   # one at a time, never twice
f = candles("2026-12-01 10:00", [[100, 200, 0, 100]] * 5 + [[100, 101, 99, 100], [100, 116, 89, 100]])                             # the first five are before the call
d = C.follow("NAS100", {1: f}, 0.0, 1.0); assert len(d) == 1 and d[0]["status"] == "stopped" and abs(d[0]["r"] + 1.2) < 1e-9      # (-10 - 2) / 10
C.update("NAS100", "zone", [S("2026-12-01 10:20", -1, 100., 110., 85.)], T("2026-12-01 10:20"), T("2026-12-01 11:00")); assert C.open("NAS100")[0]["live"] is False
d = C.follow("NAS100", {15: candles("2026-12-01 10:00", [[100, 105, 95, 100]] * 3, 15), 1: candles("2026-12-01 10:45", [[100, 101, 84, 90]])}, 0.0, 1.0)
assert d[0]["status"] == "target hit" and abs(d[0]["r"] - 1.4) < 1e-9 and d[0]["end"] == T("2026-12-01 10:46").isoformat()         # coarse candles, then fine ones
D = calls.Calls(p); assert len(D.rows) == 2 and D.score()[1]["n"] == 2 and D.score()[1]["verdict"] == "too early to say"
D.update("NAS100", "zone", [S("2026-12-02 10:00")], T("2026-12-02 10:00"), T("2026-12-02 10:00")); assert D.follow("NAS100", {1: candles("2026-12-09 10:00", [[1, 1, 1, 1]])})[0]["status"] == "unknown" and D.score()[1]["n"] == 2
open(p, "w").write("[broken"); assert calls.Calls(p).rows == []

# ---- candle by candle gives exactly the entries of the whole history: nothing repaints
rng = np.random.default_rng(4); n = 900; c = 25000 + np.cumsum(rng.normal(0, 22, n)); o = np.r_[c[0], c[:-1]]
q = pd.DataFrame(dict(open=o, high=np.maximum(o, c) + rng.uniform(0, 14, n), low=np.minimum(o, c) - rng.uniform(0, 14, n), close=c), index=pd.date_range(T("2026-11-02 00:00"), periods=n, freq="15min"))
full = {s["at"]: s for s in calls.ote_signals(q)[0]}; L = calls.Calls(os.path.join(tempfile.mkdtemp(), "c.json"))
for i in range(300, n + 1):
    w = q.iloc[:i]; now = w.index[-1] + 15 * M; L.follow("NAS100", {15: w.tail(501)}); L.update("NAS100", "ote", calls.ote_signals(w)[0], now, now)
want = [a for a in full if a > q.index[300] + 0 * M]; got = [pd.Timestamp(r["at"]) for r in L.rows]
assert len(got) >= 5 and set(got) <= set(full) and len(set(want) - set(got)) <= 1 and all(abs(r["stop"] - full[pd.Timestamp(r["at"])]["stop"]) < 1e-9 and r["live"] for r in L.rows)
# ---- learning: skips what keeps losing, never on hindsight, and stops skipping when that costs money
from engine import calllearn as K
at = T("2026-11-05 10:00"); a1 = K.conditions(q, at, 1, 50.0); z = q.copy(); z.loc[z.index > at - 15 * M] *= 1.5; assert set(a1) == set(K.FEATS) and K.conditions(z, at, 1, 50.0) == a1      # later candles change nothing
E = calls.Calls(os.path.join(tempfile.mkdtemp(), "c.json")); d0 = T("2026-11-03 10:00"); E.seen["NAS100-zone"] = (d0 - M).isoformat(); names = []
def one(i, side, win):
    at = d0 + i * 30 * M; s = dict(strat="zone", side=side, entry=100., stop=100. - 10 * side, target=100. + 15 * side, at=at); new = E.update("NAS100", "zone", [s], at, at, q)
    px = (100 + 15 * side) if win else (100 - 10 * side); fr = pd.DataFrame([[100., max(100., px), min(100., px), px]], columns=["open", "high", "low", "close"], index=[at]); return new[0], E.follow("NAS100", {1: fr}, 0.0, 0.0)[0]
for i in range(50): new, dn = one(i, 1 if i % 2 else -1, bool(i % 2) if i % 10 else True)      # shorts lose, longs win
k = E.learned("NAS100", "zone"); assert any(d["value"] == "SHORT" for d in k["skips"]) and any(d["value"] == "LONG" for d in k["keeps"]) and not k["off"]
assert E.rows[1]["skip"] is None and dn["lesson"].startswith("RIGHT") and "SHORT calls" in E.skip("NAS100", "zone", dict(side="SHORT")) and E.skip("NAS100", "zone", dict(side="LONG", session="x")) is None
assert any(r["lesson"].startswith("WRONG") for r in E.rows) and calls.Calls(E.path).learned("NAS100", "zone") == k and json.dumps(E.score())
for r in E.rows[:24]: r["skip"] = "x"; r["r"] = 1.0
assert E.learned("NAS100", "zone")["off"] and E.skip("NAS100", "zone", dict(side="SHORT")) is None
print("mascot calls: all checks passed (%d calls replayed)" % len(got))

# ---- leader account, adding and removing copies
bots.fetch = lambda *a, **k: (_ for _ in ()).throw(OSError("offline")); src = {}
B = bots.Bots(tempfile.mkdtemp(), lambda: src); cp = lambda: [b for b in B.bots.values() if b.kind == "copy"]
assert len(cp()) == 10 and B.leader() is None
first = B.bots["copy"]; assert B.remove("copy"); first.save(); assert not os.path.exists(first.path) and len(cp()) == 9     # the first copy goes too, and stays gone
keep = next(b for b in cp() if b.params["source"] == "Opening Range 30"); keep.trades = [dict(date="2026-12-01", slot=1, usd=1.0)]
B.follow("Opening Range 30"); assert B.leader() == "Opening Range 30" and all(b.running for b in cp()) and len(keep.trades) == 1     # already following: record kept
bid = B.add("copy", acct="Topstep 50K"); x = B.bots[bid]; assert x.running and x.params["source"] == "Opening Range 30" and x.params["acct"] == "Topstep 50K" and B.meta[bid]["label"] == "Copy 1"
me = B.meta["vest500"]["label"]; B.follow(me); assert B.leader() == me and not any(b.trades for b in cp())
t = pd.Timestamp.now(tz=NY) + M; tr = dict(date=t.strftime("%Y-%m-%d"), time=t.strftime("%H:%M"), slot=5, side="LONG", entry=28000.0, exit=28020.0, pts=20.0, qty=0.3, why="target (manual buy)", stop_pts=10.0, usd=6.0)
src[me] = bots.Source(lambda: [tr, dict(tr, slot=6, mkt="BTC")], lambda: 0.0, lambda: 1.0, True, True)
for b in cp(): b._copy(src)
assert all(len(b.trades) == (2 if b.vest() else 1) for b in cp()) and all(b.trades[0]["usd"] > 0 for b in cp())             # your own trade reaches every copy; Bitcoin only Vest
B.rename("vest500", "Main"); assert B.leader() == "Main"
for b in cp(): assert B.remove(b.id)
assert not cp() and B.bots[B.add("copy")].params["source"] == "Main" and not B.remove("vest500") and B.remove("orb30") and "orb30" not in bots.Bots(B.folder, dict).bots
print("leader account and removable copies: all checks passed"); os._exit(0)
