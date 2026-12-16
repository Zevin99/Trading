"""Build seed_strategies.json: for each book (setup, timeframe) run a restricted search on the historical NQ data and keep
the best strategy by TRAIN t (validation is shown, never used to pick)."""
import json, sys, time
sys.path.insert(0, ".")
from engine import data, search
BOOKS = {"FVG 5m": (0, 5), "FVG 1m": (0, 1), "Supertrend 5m": (4, 5), "Order Block 5m": (3, 5)}
d5, d1 = data.load_sessions("data/NQ_1m.parquet", None, lambda s: None, both=True)
out = {}
for name, (su, tf) in BOOKS.items():
    e = search.Engine(d5, ledger_path=None, seed=21, data1=d1, setups=[su], log=lambda *x: None)
    e.grid["tf"] = [tf]
    t = time.time(); e.search(generations=25, pop=90)
    r = e.gauntlet(k=10)
    rows = sorted([x for x in e.led.rows if x["n_tr"] >= search.MIN_TRAIN_TRADES], key=lambda x: -x["t_tr"])
    best = rows[0]
    out[name] = dict(g=best["g"], t_tr=best["t_tr"], t_va=best["t_va"], m_tr=best["m_tr"], m_va=best["m_va"],
                     trials=e.led.trials, verdict=r["verdict"], chance_bar=r["chance_bar"])
    print(name, "%.0fs" % (time.time() - t), r["verdict"], "train t %+.2f val t %+.2f" % (best["t_tr"], best["t_va"]), search.describe(best["g"]), flush=True)
json.dump(out, open("seed_strategies.json", "w"), indent=1)
