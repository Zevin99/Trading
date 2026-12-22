"""Volume Spike bot, bot restart and auto-update rules, without internet: python tests/test_auto.py"""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, pandas as pd
from engine import bots, orb30 as R, volspike as V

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

B = bots.Bots(tempfile.mkdtemp(), lambda: {})
assert B.bots["volspike"].running and B.bots["orb30"].running                                                  # starts by itself
B.remove("volspike"); B2 = bots.Bots(B.folder, lambda: {}); assert "volspike" not in B2.bots   # stays removed
assert "orb30" in B2.bots; assert not B2.revive(); B2.beat = time.time() - 999; assert B2.revive() and B2.gen == 1
print("locked-rules bots and restarts: all checks passed (%d trades)" % len(full))

os.environ["NO_BROWSER"] = "1"
import desk_app as A
calls = []; A.install_update = lambda: calls.append(1); A.time.sleep = lambda s: None
A.updater.latest = lambda t: dict(run=50); A.updater.current = lambda h: dict(run=43)
A.STATE_DIR = tempfile.mkdtemp()
def go(**k):
    calls.clear(); A.FROZEN = k.get("frozen", True); A.SETTINGS["auto_update"] = k.get("on", True)
    for x in A.BOTS.bots.values(): x.pos = None
    if k.get("open"): A.BOTS.bots["manual"].pos = dict(side=1, entry=1.0, stop=None, target=None, qty=1, ts="x")
    A.auto_update(); return len(calls)
assert go(on=False) == 0 and go(frozen=False) == 0 and go(open=True) == 0          # off / not the exe / a trade is open
assert go() == 1 and go() == 0                                                     # installs once, never loops
A.updater.latest = lambda t: dict(run=43); os.remove(os.path.join(A.STATE_DIR, "auto_update.tried")); assert go() == 0
print("auto-update rules: all checks passed"); os._exit(0)
