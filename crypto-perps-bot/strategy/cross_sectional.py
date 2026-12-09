#!/usr/bin/env python3
"""Cross-sectional momentum backtest (reconstructed research skeleton).

Long top-FRAC / short bottom-FRAC of an 8-coin basket by LOOKBACK-day return, weekly
rebalance. Prints full-period + per-"year" stats and a flip test. See strategy/README.md
for the real historical finding (this uses synthetic data unless --network is passed).

Usage:  python cross_sectional.py [--lookback 14] [--frac 0.30] [--network]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import farmlib as F  # noqa: E402

UNIVERSE = ["BTC", "ETH", "SOL", "DOGE", "LTC", "BCH", "LINK", "ADA"]


def run(daily):
    if not daily:
        return {"days": 0}
    mean = sum(daily) / len(daily)
    sd = math.sqrt(sum((x - mean) ** 2 for x in daily) / max(1, len(daily) - 1))
    eq = 1.0
    for x in daily:
        eq *= (1 + x)
    return {"days": len(daily), "sharpe": round(mean / sd * math.sqrt(365), 3) if sd else 0,
            "total_return": round(eq - 1, 4)}


def backtest(lookback, frac, network):
    series = {c: F.daily_closes(c, n=800, allow_network=network)[0] for c in UNIVERSE}
    m = min(len(v) for v in series.values())
    series = {c: v[-m:] for c, v in series.items()}
    k = max(1, int(len(UNIVERSE) * frac))
    daily, w = [], {c: 0.0 for c in UNIVERSE}
    for t in range(lookback + 1, m):
        if (t - lookback - 1) % 7 == 0:
            mom = {c: series[c][t - 1] / series[c][t - 1 - lookback] - 1 for c in UNIVERSE}
            r = sorted(mom, key=mom.get)
            w = {c: 0.0 for c in UNIVERSE}
            for c in r[-k:]:
                w[c] = 0.20 / (2 * k)
            for c in r[:k]:
                w[c] = -0.20 / (2 * k)
        daily.append(sum(w[c] * (series[c][t] / series[c][t - 1] - 1) for c in UNIVERSE))
    return daily


def main(argv):
    lb = F.arg_val(argv, "--lookback", 14, int)
    frac = F.arg_val(argv, "--frac", 0.30, float)
    net = "--network" in argv
    daily = backtest(lb, frac, net)
    print(f"source: {'coinbase' if net else 'synthetic'}  lookback={lb}  frac={frac}")
    print("full       ", run(daily))
    chunk = max(1, len(daily) // 5)
    for i in range(0, len(daily), chunk):
        print(f"  slice {i//chunk+1}  ", run(daily[i:i + chunk]))
    print("flip test (reversed; should be worse):", run([-x for x in daily]))


if __name__ == "__main__":
    main(sys.argv[1:])
