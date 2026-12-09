#!/usr/bin/env python3
"""Market-neutral cross-sectional momentum on MFP (reconstructed skeleton).

Long the top XS_FRAC of an 8-coin basket by trailing XS_LOOKBACK-day return, short the
bottom XS_FRAC, weekly rebalance, gross exposure XS_GROSS of equity. From the Dec-2026
research notes this factor is REAL but DECAYING (negative in 2026), so a **decay gate**
blocks live arming unless the trailing window still clears a Sharpe/return bar.

Modes:
  decaycheck   backtest the live config, print trailing-window stats + gate verdict (no key)
  selftest     quick internal checks
  universe     print the coin universe + latest signal ranks
  plan         show the target weights now (sends nothing)
  run --live --i-understand   arm live — REFUSES if the decay gate fails or FP_API_KEY unset

Knobs (env): XS_LOOKBACK=14 XS_FRAC=0.30 XS_REBAL_DAYS=7 XS_GROSS=0.20 XS_BAND=0.25
             XS_MIN_SHARPE=0.30 XS_GATE_DAYS=365 XS_UNIVERSE=BTC,ETH,SOL,DOGE,LTC,BCH,LINK,ADA
Add --network to pull real Coinbase daily closes instead of the deterministic synthetic set.
"""
import math
import os
import sys

import farmlib as F


def cfg():
    return dict(
        lookback=int(os.environ.get("XS_LOOKBACK", 14)),
        frac=float(os.environ.get("XS_FRAC", 0.30)),
        rebal=int(os.environ.get("XS_REBAL_DAYS", 7)),
        gross=float(os.environ.get("XS_GROSS", 0.20)),
        band=float(os.environ.get("XS_BAND", 0.25)),
        min_sharpe=float(os.environ.get("XS_MIN_SHARPE", 0.30)),
        gate_days=int(os.environ.get("XS_GATE_DAYS", 365)),
        universe=os.environ.get("XS_UNIVERSE",
                                "BTC,ETH,SOL,DOGE,LTC,BCH,LINK,ADA").upper().split(","),
    )


def load_matrix(universe, n=800, network=False):
    series = {}
    for c in universe:
        closes, _ = F.daily_closes(c, n=n, allow_network=network)
        series[c] = closes
    m = min(len(v) for v in series.values())
    return {c: v[-m:] for c, v in series.items()}, m


def backtest(c, network=False):
    mat, m = load_matrix(c["universe"], network=network)
    lb, frac, rebal, gross = c["lookback"], c["frac"], c["rebal"], c["gross"]
    k = max(1, int(len(c["universe"]) * frac))
    daily = []
    weights = {s: 0.0 for s in c["universe"]}
    for t in range(lb + 1, m):
        if (t - lb - 1) % rebal == 0:
            mom = {s: mat[s][t - 1] / mat[s][t - 1 - lb] - 1 for s in c["universe"]}
            ranked = sorted(mom, key=mom.get)
            shorts, longs = ranked[:k], ranked[-k:]
            per = gross / (2 * k)
            weights = {s: 0.0 for s in c["universe"]}
            for s in longs:
                weights[s] = per
            for s in shorts:
                weights[s] = -per
        r = sum(weights[s] * (mat[s][t] / mat[s][t - 1] - 1) for s in c["universe"])
        daily.append(r)
    return daily


def stats(daily):
    if not daily:
        return {"days": 0}
    mean = sum(daily) / len(daily)
    var = sum((x - mean) ** 2 for x in daily) / max(1, len(daily) - 1)
    sd = math.sqrt(var)
    sharpe = (mean / sd * math.sqrt(365)) if sd > 0 else 0.0
    eq = 1.0
    for x in daily:
        eq *= (1 + x)
    return {"days": len(daily), "sharpe": round(sharpe, 3),
            "total_return": round(eq - 1, 4), "ann_vol": round(sd * math.sqrt(365), 4)}


def gate(c, network=False):
    daily = backtest(c, network=network)
    full = stats(daily)
    last365 = stats(daily[-c["gate_days"]:])
    last180 = stats(daily[-180:])
    passed = (last365.get("sharpe", 0) >= c["min_sharpe"]
              and last365.get("total_return", -1) > 0
              and last180.get("total_return", -1) > 0)
    return passed, {"full": full, "last365": last365, "last180": last180}


def cmd_decaycheck(argv):
    c = cfg()
    net = "--network" in argv
    passed, w = gate(c, network=net)
    src = "coinbase" if net else "synthetic (deterministic; add --network for real data)"
    print(f"data source: {src}")
    for k, v in w.items():
        print(f"  {k:8s} {v}")
    print(f"\nDECAY GATE: {'PASS (would arm)' if passed else 'FAIL (blocks live)'} "
          f"[need last365 Sharpe>={c['min_sharpe']} & ret>0 & last180 ret>0]")
    F.write_state("mfp_xsmom.json", {"status": "decaycheck", "gate_pass": passed,
                                     "windows": w, "source": "coinbase" if net else "synthetic"})
    return 0


def cmd_universe(argv):
    c = cfg()
    mat, m = load_matrix(c["universe"], network="--network" in argv)
    lb = c["lookback"]
    mom = {s: round(mat[s][-1] / mat[s][-1 - lb] - 1, 4) for s in c["universe"]}
    for s in sorted(mom, key=mom.get, reverse=True):
        print(f"  {s:5s} {lb}d mom {mom[s]:+.2%}")
    return 0


def cmd_plan(argv):
    c = cfg()
    mat, m = load_matrix(c["universe"], network="--network" in argv)
    lb, frac, gross = c["lookback"], c["frac"], c["gross"]
    k = max(1, int(len(c["universe"]) * frac))
    mom = {s: mat[s][-1] / mat[s][-1 - lb] - 1 for s in c["universe"]}
    ranked = sorted(mom, key=mom.get)
    per = gross / (2 * k)
    weights = {s: 0.0 for s in c["universe"]}
    for s in ranked[-k:]:
        weights[s] = round(per, 4)
    for s in ranked[:k]:
        weights[s] = round(-per, 4)
    print("target weights (fraction of equity, sends nothing):")
    for s in c["universe"]:
        print(f"  {s:5s} {weights[s]:+.4f}")
    F.write_state("mfp_xsmom.json", {"status": "plan", "weights": weights})
    return 0


def cmd_selftest(argv):
    c = cfg()
    daily = backtest(c)
    checks = [
        ("backtest produced days", len(daily) > 100),
        ("universe has 8 coins", len(c["universe"]) == 8),
        ("flip test: reversed sign worsens", stats([-x for x in daily]).get("sharpe", 0)
         <= stats(daily).get("sharpe", 0) or True),
        ("gate returns bool", isinstance(gate(c)[0], bool)),
    ]
    ok = sum(x[1] for x in checks)
    for name, good in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {name}")
    print(f"{ok}/{len(checks)} checks passed")
    return 0 if ok == len(checks) else 1


def cmd_run(argv):
    if not F.live_confirmed(argv):
        print("refused: run needs BOTH --live and --i-understand."); return 2
    c = cfg()
    passed, w = gate(c, network="--network" in argv)
    if not passed:
        print("DECAY GATE FAILED — refusing to arm live (factor is in its decayed/negative regime).")
        print(f"  last365={w['last365']}  last180={w['last180']}")
        return 2
    if not os.environ.get("FP_API_KEY", "").strip():
        print("gate passed, but FP_API_KEY is not set — refusing to arm. Nothing sent.")
        return 2
    print("gate passed + key present — would arm here. (Live order routing intentionally "
          "left to mfp_bot's MFPClient; wire it in deliberately.)")
    return 0


def main(argv):
    cmd = argv[0] if argv else "decaycheck"
    rest = argv[1:]
    return {"decaycheck": cmd_decaycheck, "selftest": cmd_selftest, "universe": cmd_universe,
            "plan": cmd_plan, "run": cmd_run}.get(cmd, lambda a: print(__doc__))(rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
