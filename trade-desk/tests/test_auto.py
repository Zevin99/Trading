"""Volume Spike bot, bot restart and auto-update rules, without internet: python tests/test_auto.py"""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, pandas as pd
from engine import bots, gap45 as G, orb30 as R, volspike as V

NY = "America/New_York"
rng = np.random.default_rng(3); rows = []; px = 20000.0
days = pd.bdate_range(end=pd.Timestamp.now().normalize() - pd.Timedelta(days=1), periods=40)
for n, d in enumerate(days):
    for i in range(0, 24 * 12):
        ts = d + pd.Timedelta(minutes=5 * i); hm = i * 5; o = px
        c = o + rng.normal(0, 4); v = 1000.0 + rng.integers(0, 200)
        if n in (33, 36) and hm == 660: c, v = o - (30 if n == 33 else 200), 6000.0       # two selling spikes, the second with a wide stop
        rows.append((ts, o, max(o, c) + 1, min(o, c) - 1, c, v)); px = c
feed = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"]).set_index("ts").tz_localize(NY, ambiguous="NaT", nonexistent="shift_forward")
feed = feed[feed.index.notna() & ~feed.index.duplicated()]

full, _, _ = V.trades(feed, 0.9, 0.5)
assert any(t["side"] == -1 and t["ts"].date() == days[33].date() for t in full)
for cut in range(len(feed) - 2300, len(feed), 97):                 # no look-ahead: a shorter history gives the same finished trades
    part, live, _ = V.trades(feed.iloc[:cut], 0.9, 0.5)
    assert [(t["ts"], t["exit"], t["why"]) for t in part] == [(t["ts"], t["exit"], t["why"]) for t in full[:len(part)]], cut
    if live: assert (live["ts"], live["entry"], live["stop"]) == tuple(full[len(part)][k] for k in ("ts", "entry", "stop"))

# the quarterly contract switch: same bars with and without a fake 270-point jump in the middle of a session
from engine import roll
sw = feed.index[(feed.index.normalize() == days[35].tz_localize(NY)) & (feed.index.hour == 11) & (feed.index.minute == 30)][0]
raw = feed.copy(); P = ["open", "high", "low", "close"]; raw.loc[raw.index < sw, P] -= 270.0; raw.loc[sw, "low"] -= 270.0; raw.loc[sw, "open"] -= 270.0; raw.loc[sw, "volume"] *= 2
fixed, at, pts = roll.fix(raw, feed); assert at == sw and abs(pts - 270) < 1e-6 and np.allclose(fixed[P], feed[P]) and fixed.at[sw, "volume"] == feed.at[sw, "volume"]
assert roll.fix(feed, feed)[1] is None and roll.fix(feed, feed + 50)[1] is None and roll.fix(feed.iloc[:10], feed)[1] is None
odd = feed.copy(); odd.iloc[500, 3] += 400; assert roll.fix(odd, feed)[1] is None                  # one bad print is not a switch
assert roll.contracts(pd.Timestamp("2026-12-14")) == ["NQZ26.CME", "NQH27.CME"] and roll.contracts(pd.Timestamp("2026-12-19"))[0] == "NQH27.CME"
def got(i, r, s):
    if s.startswith("NQ") and s != roll.contracts(pd.Timestamp.now())[0]: return feed
    raise OSError("404")
roll._CACHE.clear(); assert np.allclose(roll.clean(raw, "5m", "60d", got)[P], feed[P]); roll._CACHE.clear()
def none(*a): raise OSError("offline")
assert roll.clean(raw, "5m", "60d", none) is raw; roll._CACHE.clear()

bots.fetch = lambda *a, **k: feed
bots.regime = lambda d: (0, 0.0)
folder = tempfile.mkdtemp()
b = bots.Bot("v", "volspike", folder); b.start(); b.started = days[30].tz_localize(NY).isoformat()
b.step(feed, {})
want = [t for t in full if t["ts"] >= days[30].tz_localize(NY)]
assert [t["key"] for t in b.trades] == [str(t["ts"]) for t in want] and len(want) >= 2
skipped = [t for t in b.trades if t.get("blocked")]
assert skipped and all(t["stop_pts"] > 120 for t in skipped) and len(b.counted()) == len(want) - len(skipped)
n = len(b.trades); b._vs_t = 0; b.step(feed, {}); assert len(b.trades) == n        # never recorded twice
b2 = bots.Bot("v", "volspike", folder); b2._vs_t = 0; b2.step(feed, {}); assert len(b2.trades) == n   # nor after a restart
b.set_params(dict(qty=5, stop=1)); assert "qty" not in b.params                    # rules are locked

# Opening Range 30: same guarantees
full2, _, _ = R.trades(feed, 0.9, 0.5)
assert len(full2) > 20 and len({t["ts"].date() for t in full2}) == len(full2)      # at most one a day
for t in full2:
    g = feed[feed.index.normalize() == t["ts"].normalize()]; r = g[(g.index.hour * 60 + g.index.minute >= 570) & (g.index.hour < 10)]
    assert t["stop"] == (r.low.min() if t["side"] == 1 else r.high.max()) and 600 <= t["ts"].hour * 60 + t["ts"].minute < 750
for cut in range(len(feed) - 2300, len(feed), 41):
    part, live, _ = R.trades(feed.iloc[:cut], 0.9, 0.5)
    assert [(t["ts"], t["exit"], t["why"]) for t in part] == [(t["ts"], t["exit"], t["why"]) for t in full2[:len(part)]], cut
    if live: assert (live["ts"], live["entry"], live["stop"]) == tuple(full2[len(part)][k] for k in ("ts", "entry", "stop"))
o = bots.Bot("o", "orb30", folder); o.start(); o.started = days[30].tz_localize(NY).isoformat(); o.step(feed, {})
want = [t for t in full2 if t["ts"] >= days[30].tz_localize(NY)]
assert [t["key"] for t in o.trades] == [str(t["ts"]) for t in want] and want and all(t["target_pts"] is None for t in o.trades)
n = len(o.trades); o = bots.Bot("o", "orb30", folder); o._vs_t = 0; o.step(feed, {}); assert len(o.trades) == n
noon = days[-1].tz_localize(NY) + pd.Timedelta(hours=15); o._vs_t = 0; keep = bots.fetch
bots.fetch = lambda *a, **k: feed[feed.index < noon]; o.trades = []; o.step(feed, {}); json.dumps(o.view(20000.0), default=str); bots.fetch = keep

# Gap-Up Range 45: same guarantees, on a feed whose days open higher
up = feed.copy(); k = up.index.hour * 60 + up.index.minute; lift = up.index.tz_localize(None).normalize().map({d: 250.0 * n for n, d in enumerate(days)}).values
for c in ("open", "high", "low", "close"): up[c] += lift + np.where(k >= 630, (k - 630) * 0.3, 0)
full3, _, _ = G.trades(up, 0.9, 0.5)
assert len(full3) > 5 and all(t["side"] == 1 and t["target"] is None and 620 <= t["ts"].hour * 60 + t["ts"].minute <= 840 for t in full3)
assert len({t["ts"].date() for t in full3}) == len(full3) and G.trades(up, 0.9, 0.5, since=days[30].tz_localize(NY))[0] == [t for t in full3 if t["ts"] >= days[30].tz_localize(NY)]
for cut in range(len(up) - 2300, len(up), 41):
    part, live, _ = G.trades(up.iloc[:cut], 0.9, 0.5)
    assert [(t["ts"], t["exit"], t["why"]) for t in part] == [(t["ts"], t["exit"], t["why"]) for t in full3[:len(part)]], cut
    if live: assert (live["ts"], live["entry"], live["stop"]) == tuple(full3[len(part)][q] for q in ("ts", "entry", "stop"))
assert not G.trades(feed.assign(open=20000.0, high=20001.0, low=19999.0, close=20000.0), 0.9, 0.5)[0]                # no gap, no trade
assert G.rolled(pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-21")) and not G.rolled(pd.Timestamp("2026-12-21"), pd.Timestamp("2026-12-22"))
bots.fetch = lambda *a, **k: up
z = bots.Bot("z", "gap45", folder); z.start(); z.started = days[25].tz_localize(NY).isoformat(); z.step(up, {})
want = [t for t in full3 if t["ts"] >= days[25].tz_localize(NY)]; assert [t["key"] for t in z.trades] == [str(t["ts"]) for t in want] and want
n = len(z.trades); z = bots.Bot("z", "gap45", folder); z._vs_t = 0; z.step(up, {}); assert len(z.trades) == n
for hh in (10, 11, 15):
    z.trades = []; z._vs_t = 0; bots.fetch = lambda *a, **k: up[up.index < want[-1]["ts"].normalize() + pd.Timedelta(hours=hh)]; z.step(up, {}); json.dumps(z.view(20000.0), default=str)
bots.fetch = keep

B = bots.Bots(tempfile.mkdtemp(), lambda: {})
assert B.bots["volspike"].running and B.bots["orb30"].running and B.bots["gap45"].running                                                  # starts by itself
B.remove("volspike"); B2 = bots.Bots(B.folder, lambda: {}); assert "volspike" not in B2.bots   # stays removed
assert "orb30" in B2.bots; assert not B2.revive(); B2.beat = time.time() - 999; assert B2.revive() and B2.gen == 1
print("locked-rules bots and restarts: all checks passed (%d trades)" % len(full))

# ten copy bots, already running, each at its own website's fees and slippage
C = bots.Bots(tempfile.mkdtemp(), lambda: {}); cp = [x for x in C.bots.values() if x.kind == "copy"]
assert len(cp) == 10 and all(x.running for x in cp) and {x.params["acct"] for x in cp} == set(bots.ACCTS) and C.bots["zonekiller" if "zonekiller" in C.bots else "volspike"].running
C2 = bots.Bots(C.folder, lambda: {}); assert sum(x.kind == "copy" for x in C2.bots.values()) == 10       # not added again
bots.COSTS["Topstep 50K"].update(fee=0.74, slip=0.25); bots.COSTS["Vest $500"].update(slip=1.0); bots.sim.FEE, bots.sim.SLIP = 0.95, 0.5
now = pd.Timestamp.now(tz=NY); lead = bots.Bot("lead", "volspike", tempfile.mkdtemp())
T0 = dict(date=now.strftime("%Y-%m-%d"), time="23:59", slot=1, side="LONG", entry=20000.5, exit=20049.5, stop_pts=30.0, qty=1, why="stop (x)", pts=49.0 - 0.95, usd=(49.0 - 0.95) * 2)
T1 = dict(T0, slot=2, why="target (x)", exit=20050.0, pts=49.5 - 0.95)
src = bots.Source(lambda: [T0, T1, dict(T0, slot=3, blocked="risk limit")], lambda: 0.95, lambda: 0.5)
def follow(acct, m=1.0):
    x = bots.Bot("c", "copy", tempfile.mkdtemp()); x.params.update(acct=acct, source="S", mult=m); x.start(); x.started = (now - pd.Timedelta(days=1)).isoformat()
    x.step(feed, {"S": src}); x.step(feed, {"S": src}); assert len(x.trades) == 2; return x        # skipped trades are not copied, nothing twice
near = lambda a, b: abs(a - b) < 0.011
m = follow("MFFU 25K"); assert near(m.trades[0]["usd"], 49.0 * 2 - 1.90) and near(m.trades[0]["fee_usd"], 1.90) and near(m.trades[0]["slip_usd"], 2.0) and near(m.trades[1]["slip_usd"], 1.0)
assert near(follow("MFFU 25K", 3.0).trades[0]["usd"], 3 * (98 - 1.90))
s = follow("Topstep 50K"); assert near(s.trades[0]["usd"], (49.0 + 0.25 * 2) * 2 - 0.74) and near(s.trades[1]["usd"], (49.5 + 0.25) * 2 - 0.74) and s.acct_state()["target"] == 3000
v = follow("Vest $500"); q = v.trades[0]["qty"]; assert near(q, 0.1) and near(v.trades[0]["usd"], (49.0 - 0.5 * 2) * q - 0.000025 * (20000.5 + 20049.5) * q)
assert v.view(20000.0)["costs"]["site"] == "Vest Markets" and v.view(20000.0)["costs"]["fees"] > 0
b = bots.Bot("m", "manual", tempfile.mkdtemp()); b.params.update(acct="Topstep 50K", stop=0.0, target=0.0); b.manual("buy", 20000.0); b.manual("flatten", 20010.0)
assert near(b.trades[0]["usd"], (10 - 0.5) * 2 - 0.74) and near(b.trades[0]["fee_usd"], 0.74)
C.rename("volspike", "Leader X"); assert all(x.params["source"] == "Leader X" for x in C.bots.values() if x.kind == "copy" and x.id in ("copy", "copy_2", "copy_3"))
print("copy bots and website costs: all checks passed")

os.environ["NO_BROWSER"] = "1"
import desk_app as A
calls = []; A.install_update = lambda: calls.append(1); A.time.sleep = lambda s: None
REAL = A.updater.latest; A.updater.latest = lambda: dict(run=50); A.updater.current = lambda h: dict(run=43)
A.STATE_DIR = tempfile.mkdtemp()
def go(**k):
    calls.clear(); A.FROZEN = k.get("frozen", True); A.SETTINGS["auto_update"] = k.get("on", True)
    for x in A.BOTS.bots.values(): x.pos = None
    if k.get("open"): A.BOTS.bots["manual"].pos = dict(side=1, entry=1.0, stop=None, target=None, qty=1, ts="x")
    A.auto_update(); return len(calls)
assert go(on=False) == 0 and go(frozen=False) == 0 and go(open=True) == 0          # off / not the exe / a trade is open
assert go() == 1 and go() == 0                                                     # installs once, never loops
A.updater.latest = lambda: dict(run=43); os.remove(os.path.join(A.STATE_DIR, "auto_update.tried")); assert go() == 0

# updates never need a key, and a busy GitHub API falls back to the public page
U = A.updater; sent = []
class Page:
    def geturl(self): return "https://github.com/x/y/releases/tag/prop-pimpin-build-77"
def net(req, timeout=0):
    sent.append(req)
    if "api.github.com" in req.full_url: raise U.urllib.error.HTTPError(req.full_url, 403, "busy", {}, None)
    return Page()
U._net = type("N", (), dict(urlopen=staticmethod(net)))
got = REAL(); assert got["run"] == 77 and got["url"].endswith("prop-pimpin-build-77/TradeDesk-Setup.exe")
assert len(sent) == 2 and not any(r.has_header("Authorization") for r in sent)
A.UPD.update(latest=got, error=None); assert A.connections()["github"] == "ok" and "key" not in A.connections()["github_detail"]
print("auto-update rules: all checks passed")

# the dashboard's strategy list: same numbers as the test registry, every bot it links to exists, best verdict first
SC = A.scorecard; reg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "strategies", "registry.json"))); rows = SC.rows()
assert {r["key"]: r["usd"] for r in rows} == {k: v.get("usd") for k, v in reg.items()}, "copy strategies/registry.json to trade-desk/engine/strategies.json"
assert all(r["kind"] is None or r["kind"] in bots.KINDS for r in rows) and [SC.ORDER.get(r["verdict"], 3) for r in rows] == sorted(SC.ORDER.get(r["verdict"], 3) for r in rows)
assert json.loads(json.dumps(A.state()))["strategies"] == rows
SC.FILE = "missing.json"; assert SC.rows() == rows
print("strategy list: all checks passed (%d strategies)" % len(rows))

# where you bought and sold on paper: a Vest trade at its exact price, an NQ-priced one on Vest's candle, only your own accounts
nw = pd.Timestamp.now(tz=NY).floor("min"); e = int(nw.timestamp()); one = lambda **k: dict(dict(date=nw.strftime("%Y-%m-%d"), slot=e, mins=5, side="LONG", entry=100.0, exit=110.0, usd=2.5), **k)
for x in A.BOTS.bots.values(): x.trades, x.pos = [], None
A.vestfeed.bars = lambda *a: pd.DataFrame(dict(close=np.arange(30.0) + 500), index=pd.date_range(end=nw, periods=30, freq="min"))
A.BOTS.bots["vest500"].trades = [one(), one(slot=e - 60, mkt="BTC")]; A.BOTS.bots["manual"].trades = [one(side="SHORT", usd=-1.0)]; A.BOTS.bots["scalper"].trades = [one()]
A.BOTS.bots["vest500"].pos = dict(side=-1, entry=99.0, stop=109.0, target=79.0, qty=1, ts=str(nw), acct="vest")
m = A.paper_marks("NAS100"); assert m["today"] == dict(n=2, won=1, usd=1.5) and len(m["marks"]) == 5 and len({x["id"] for x in m["marks"]}) == 5
v = [x for x in m["marks"] if x["id"].startswith("vest500")]; assert [(x["t"], x["buy"], x["price"]) for x in v] == [(e - 300, True, 100.0), (e, False, 110.0), (e, False, 99.0)] and v[1]["result"] == "+$2.50"
q = [x for x in m["marks"] if x["id"].startswith("manual")]; assert [(x["buy"], x["price"], x["fill"]) for x in q] == [(False, 524.0, 100.0), (True, 529.0, 110.0)]
assert len(A.paper_marks("BTC")["marks"]) == 2
print("paper buy and sell marks: all checks passed"); os._exit(0)
