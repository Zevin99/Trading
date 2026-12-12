# daybot RULES.md draft v1 (FVG return) - backtest

Script: `backtest/fvg_rules.py` (real 1-minute NQ bars, MNQ prices, $2/pt). Rules are fixed and were not tuned.
Tuning period 2016-01-04 .. 2025-11-26 (2,393 sessions). Hold-out 2025-12-01 .. 2026-11-25 (241 sessions), run once.
Costs: 1 tick slippage on entry and stop exits, $1.24 round turn per micro. Stop and target in the same minute = stop first.

| $250 risk/trade, both sides | trades | win rate | avg win | avg loss | profit factor | net | max DD |
|---|---|---|---|---|---|---|---|
| Tuning period | 3,423 | 36.8% | $345 | -$195 | 1.03 | +$12.5k | $21.4k |
| Hold-out | 321 | 29.6% | $367 | -$200 | 0.77 | -$10.3k | $11.2k |

1 MNQ both sides: tuning PF 1.07 (+$7.4k), hold-out PF 0.80 (-$4.5k). Average R per trade ~0 in tuning, -0.17 in the hold-out.
Buy and hold: +463% (max DD 35%) in the tuning period, +2.4% (max DD 20%) in the hold-out.
The 2.5% daily-loss rule never triggered. MFFU 25K ($1,000 trailing floor): $250 risk blows the account 12 times in the tuning period
and 11 times in the hold-out (both sides). Even 1 MNQ blows it 2 and 4 times.
Caveats: FOMC/CPI not excluded (no calendar), NFP approximated as the first Friday; "inside the day's range" is always true as written.
