"""The real-account tracker: balance from the numbers on the page, closed trades from balance moves, and the MFFU loss limit."""
import json, os, sys, tempfile
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine.realacct import Real, day, NY
f = os.path.join(tempfile.mkdtemp(), "r.json"); t = datetime(2026, 12, 22, 10, 0, tzinfo=NY).timestamp(); R = Real(f)
def go(eq, op, n=2, acct="1234", dt=3):
    global t
    for _ in range(n): t += dt; R.update(dict(equity=eq, open=op, acct=acct), t)
    return R.view(t)
assert R.view(t)["state"] == "off" and R.view(t)["equity"] is None
R.update(dict(equity=None, login=True), t); assert R.view(t)["state"] == "login"
R.update(dict(equity=None, login=False), t); assert R.view(t)["state"] == "nonumbers"
v = go(25000, 0); assert v["live"] and v["balance"] == 25000 and v["room"] == 1000 and v["to_target"] == 1500 and not v["moves"]
for e in (25010.5, 25031.25, 24990): v = go(e, round(e - 25000, 2), 1)          # an open trade moves equity, not balance
assert not v["moves"] and v["open"] == -10 and v["room"] == 990
v = go(25080, 40, 1); assert not v["moves"]                                       # half-updated page: ignored
v = go(25040, 0); v = go(25038.1, 0); assert len(v["moves"]) == 1 and v["moves"][0]["usd"] == 38.1 and v["today"] == dict(n=1, won=1, usd=38.1)
t += 60; v = go(24988.1, 0); assert v["today"] == dict(n=2, won=1, usd=-11.9) and v["room"] == 988.1
t += 60; v = go(25700, 0); t += 86400; v = go(25700, 0); assert v["floor"] == 24700 and v["room"] == 1000 and v["today"]["n"] == 0      # trails yesterday's close
t += 60; v = go(26900, 0); t += 86400; v = go(26900, 0); assert v["floor"] == 25100                                                         # and locks at start + 100
t += 7200; v = go(26000, 0); assert v["moves"][0]["away"] and v["today"]["n"] == 0
v = go(50000, 0, acct="9999"); assert v["acct"] == "9999" and v["room"] is None and not v["moves"]                                         # other accounts stay apart, no guess
v = go(300, 0, acct="7777"); assert v["room"] == 1300 and v["to_target"] is None
v = go(25000, None, acct="5555"); assert v["equity"] == 25000 and v["balance"] is None
for bad in (dict(equity=float("nan"), open=0), dict(equity="25000", open=0), dict(equity=True), dict()): R.update(bad, t + 1); assert R.view(t + 1)["state"] == "nonumbers"
assert not R.view(t + 100)["live"] and R.view(t + 100)["open"] is None
R2 = Real(f); assert len(R2.accts["1234"]["moves"]) == 5 and R2.view(t + 100)["equity"] is not None; open(f, "w").write('{"a": {"bal": "x"}, "b": 3'); assert Real(f).accts == {}
assert day(datetime(2026, 12, 21, 18, 30, tzinfo=NY).timestamp()) == "2026-12-22" and day(datetime(2026, 12, 21, 16, 30, tzinfo=NY).timestamp()) == "2026-12-21"
print("real account tracker: all checks passed")
