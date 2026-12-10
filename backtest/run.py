#!/usr/bin/env python3
"""Run a farm strategy over a real data file and print an honest performance report.

  python backtest/run.py <strategy> <data.(dbn|dbn.zst|csv)> [options]

Strategies: rsi2 (daily), orb (intraday). Options:
  --initial 25000      starting equity
  --sizing contracts|notional     position sizing model (default: orb=contracts, rsi2=notional)
  --contracts 1        contracts per trade (contracts mode); --mult 2  ($/point, MNQ=2, MES=5)
  --notional 25000     USD per trade (notional mode)
  --fee-per-unit 0.62  commission $/contract/side (futures); --fee-bps 1  bps/side (crypto)
  --slippage-bps 1     slippage per fill
  --out path.json      also write {stats, equity_curve} for charting
  --resample 1min      bar size when a DBN trades schema must be aggregated
Strategy params pass through, e.g. --trail-mult 2 --buy 10 --allow-long.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine
import loader
import strategies


def _flag(argv, name, default=None, cast=str):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            try:
                return cast(argv[i + 1])
            except ValueError:
                return default
    return default


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    strat, path = argv[0], argv[1]
    if strat not in strategies.REGISTRY:
        print(f"unknown strategy '{strat}'; choose from {list(strategies.REGISTRY)}")
        return 2
    if not os.path.exists(path):
        print(f"data file not found: {path}\nPut your Databento export under data/ and pass it here.")
        return 2

    initial = _flag(argv, "--initial", 25000.0, float)
    df = loader.load(path, resample=_flag(argv, "--resample", "1min"))
    if len(df) < 30:
        print(f"only {len(df)} bars loaded — need more history for a meaningful test.")
        return 2

    spec = strategies.REGISTRY[strat]
    skw = {}
    if strat == "rsi2":
        for k, flag, cast in [("buy", "--buy", int), ("trend", "--trend", int),
                              ("exit_sma", "--exit-sma", int), ("max_hold", "--max-hold", int)]:
            v = _flag(argv, flag, None, cast)
            if v is not None:
                skw[k] = v
    if strat == "orb":
        for k, flag, cast in [("atr_len", "--atr-len", int), ("trail_mult", "--trail-mult", float)]:
            v = _flag(argv, flag, None, cast)
            if v is not None:
                skw[k] = v
        if "--allow-long" in argv:
            skw["allow_long"] = True
        if "--no-short" in argv:
            skw["allow_short"] = False
    direction = spec["fn"](df, **skw)

    default_mode = "contracts" if strat == "orb" else "notional"
    mode = _flag(argv, "--sizing", default_mode)
    sizing = {"mode": mode, "mult": _flag(argv, "--mult", 2.0 if strat == "orb" else 1.0, float)}
    if mode == "contracts":
        sizing["n"] = _flag(argv, "--contracts", 1, int)
    else:
        sizing["usd"] = _flag(argv, "--notional", initial, float)

    res = engine.run(df, direction, sizing, initial=initial,
                     fee_per_unit=_flag(argv, "--fee-per-unit", 0.0, float),
                     fee_bps=_flag(argv, "--fee-bps", 0.0, float),
                     slippage_bps=_flag(argv, "--slippage-bps", 0.0, float))

    curve = res.pop("equity_curve")
    print(f"\n{spec['desc']}")
    print(f"data: {os.path.basename(path)}  ({res['bars']} bars, {res['from']} -> {res['to']})")
    print("-" * 60)
    for k in ["net_profit", "net_profit_pct", "profit_factor", "max_drawdown",
              "max_drawdown_pct", "trades", "win_rate_pct", "avg_trade", "avg_win",
              "avg_loss", "sharpe_est", "end_equity"]:
        print(f"  {k:<18} {res[k]}")
    out = _flag(argv, "--out", None)
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump({"strategy": strat, "data": os.path.basename(path), "stats": res,
                       "equity_curve": curve}, fh)
        print(f"\nwrote {out} ({len(curve)} equity points)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
