"""The bug fixer repairs damaged saved files and loses nothing. Runs in CI on Windows: python tests/test_doctor.py"""
import json, os, sys, tempfile, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from engine import doctor, safeio

KINDS = dict(scalper=dict(params=dict(stop=16.0, acct="MFFU 25K")), manual=dict(params=dict(stop=0.0)))
DEF = dict(fee_usd=1.8, mascot=True, home_site="Topstep")
here = tempfile.mkdtemp(); st = os.path.join(here, "desk_state"); bk = os.path.join(here, "backups"); os.makedirs(st); os.makedirs(bk)
P = lambda n: os.path.join(st, n)
def put(n, t): open(P(n), "w").write(t)
def read(n): return json.load(open(P(n)))
trades = [dict(date="2026-12-10", slot=i, usd=1.0, side="LONG") for i in range(4)]
good = json.dumps(dict(kind="scalper", params=dict(stop=9.0), trades=trades))
with zipfile.ZipFile(os.path.join(bk, "backup_2026-12-11_000000.zip"), "w") as z: z.writestr("bot_scalper.json", good)
put("bot_scalper.json", good[:60]); put("book_fvg_5m.json", "")
put("settings.json", '{"fee_usd": "abc", "mascot": false, "home_site": "Topstep"}')
put("bots_index.json", '[{"id":"scalper","kind":"scalper","label":"S"},{"id":"q","kind":"gone"}]')
put("bot_manual.json", '{"kind":"manual","params":{},"trades":[{"date":"2026-12-10","slot":1,"usd":NaN}],"pos":{"side":1,"entry":NaN,"qty":1}}')
found = doctor.run(here, DEF, KINDS)
assert found and all(f["ok"] for f in found), found
assert read("bot_scalper.json")["trades"] == trades and read("bot_scalper.json")["params"]["stop"] == 9.0
assert not os.path.exists(P("book_fvg_5m.json"))
assert read("settings.json") == dict(fee_usd=1.8, mascot=False, home_site="Topstep")
assert [m["id"] for m in read("bots_index.json")] == ["scalper"]
assert read("bot_manual.json")["pos"] is None and read("bot_manual.json")["trades"] == []
assert len(os.listdir(P("broken"))) == 5                       # every original kept
assert any(f.startswith("auto_") for f in os.listdir(bk))
before = {n: open(P(n)).read() for n in os.listdir(st) if n.endswith(".json")}
assert doctor.run(here, DEF, KINDS) == []                       # healthy files are left alone
assert before == {n: open(P(n)).read() for n in os.listdir(st) if n.endswith(".json")}
try: safeio.dump(dict(a=object()), P("settings.json")); raise SystemExit("should have failed")
except TypeError: pass
assert read("settings.json")["fee_usd"] == 1.8 and not [f for f in os.listdir(st) if f.endswith(".tmp")]
print("bug fixer: all checks passed")
