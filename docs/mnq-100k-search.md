# MNQ 100k-config search: time frames and a candidate strategy

**Status: a lead, not a proven edge. Paper trade only. Nothing here places an order.**

## What was run
`backtest/data1m.py` (1-minute NQ == MNQ price, 2016-01 to 2026-11, 2,770 sessions, roll sessions dropped) -> `backtest/miner100k.py`
(numba trade simulator) -> `backtest/run100k.py` (120,000 randomly drawn configs: 75k level breaks, 25k fixed-time entries, 20k VWAP stretches).
Every config is one entry a day, filled on 1-minute bars with the usual pessimism (next-minute open + 1 tick, stop fills a tick worse and wins a
same-bar tie, $1.24 round turn), results in R. The simulator was hand-checked trade by trade (0 mismatches).

Splits: TRAIN 2016-2020 | VALIDATE 2021-2023 | HOLDOUT 2024-2026. A config passes the **gate** on train+validate only (>=100/60 trades, mean R>0
and PF>=1.15 in both, pooled t>=2.5). A **paired control** (same triggers, filters, stops, with a coin-flip side per day, independent draws)
goes through the same gate, so the false-positive rate is measured.

## Result of the search
| | configs | pass the gate | holdout profitable | holdout PF>=1.15 | holdout mean R/trade |
|---|---|---|---|---|---|
| real | 120,000 | 582 (0.48%) | 64.8% | 32.6% | +0.021 |
| random-direction control | 120,000 | 115 (0.10%) | 47.8% | 20.0% | +0.001 |
| all configs, no gate | 120,000 | - | 43.2% | - | -0.009 |

So the gate is ~4x enriched against chance, about a fifth of the passers are expected to be noise, and the rest keep a **small** edge out of
sample (about +0.02R a trade across the passers). This is not "100k backtests, here is the winner": one in five of the best-looking configs is luck.

## Which time frames work (marginals over the dense grids, `backtest/dense100k.py`)
* **Only follow-through survives.** 0 of 37,742 fade configs and 0 of 24,840 short-only configs passed. Fixed-time entries ("buy at 10:30") do
  no better than the control after holdout (43% profitable = the base rate). Overnight / prior-day level breaks did not hold up (37% / 51%).
* **Opening-range breakouts, long, held to the close** are where nearly all passers are (431 of 582 hold to 15:55; 30/60/120-minute exits
  rarely pass). The opening-range window barely matters (15-90 min all work; 45-60 min slightly best on train+validate).
* **Bar time frame:** 5-minute closes were best on the holdout (+0.040R), 15-minute and 1-minute close behind (+0.025/+0.024), 30-minute weakest (+0.016).
  Entry cutoff (11:30 / 12:30 / 14:00) barely matters; later cutoffs are marginally better. Tighter stops (0.15-0.25 ATR) beat 0.6-1.5 ATR.
* **The state filter does the work:** on **gap-up days (gap > +0.15%)** 90.6% of the 2,832 long opening-range-break configs were profitable in
  train, validate **and** holdout (mean R +0.106 / +0.129 / +0.055). Always buying at a fixed time on the same days earns ~0 (R -0.011..+0.021),
  so the breakout adds the edge, it is not just drift. Overnight-up days work nearly as well.
* **Plain time-of-day drift is nil:** no 30-minute block of the session has a meaningful average move (|t|<=2.1 for every block), so there is no
  "best clock time to buy"; the edge is conditional (gap-up + range break -> continuation).

## Candidate A (the middle of the plateau; not the maximum)
Long when a **5-minute bar closes above the 45-minute opening-range high** (first possible 10:20, median entry 10:45, 90% by 12:25, last 14:00) on a
day that **opened more than +0.15% above the prior close**; stop **0.25 ATR(14 daily)** below the entry; **no target**; exit 15:55. One MNQ, 1 trade a day at most.

| 1 MNQ, net of costs | trades | net | avg/trade | win | PF | max DD | t |
|---|---|---|---|---|---|---|---|
| train 2016-20 | 265 | $4,711 | $17.8 | 54% | 1.68 | $522 | 2.9 |
| validate 2021-23 | 160 | $7,231 | $45.2 | 58% | 1.92 | $649 | 3.5 |
| **holdout 2024-26** | 165 | $5,874 | $35.6 | 53% | 1.53 | $1,196 | 2.2 |
| all | 590 | $17,817 | $30.2 | 55% | 1.69 | $1,196 | 4.7 |

By year: 2016 +93, 2017 +560, 2018 +852, 2019 +427, 2020 +2,779, 2021 +2,341, 2022 +3,087, 2023 +1,804, 2024 +3,367, **2025 +54**, 2026 +2,453 (to Nov).
Excluding 2026 it still makes $15,363 (PF 1.71). Robustness: every gap threshold from 0% to 0.75% works (holdout PF 1.47-2.06, better for bigger gaps);
+$8 a trade of extra cost still leaves PF 1.33-1.70.

## Honest limits (read these before trusting it)
1. **Selection.** 120,000 configs were drawn and the plateau was found by looking. About 20% of gate passers are expected to be chance.
   The holdout is not pristine: I read it for the gate passers (once) and I looked at holdout columns of the dense grids and of five near-identical
   variants (A-E). The *region* (long opening-range break on gap-up days, held to the close) was picked from train+validate, the parameters
   (45 min, 5-min bars, 0.25 ATR) are middle values, but A is the best of the five variants I showed. Expect the live edge to be smaller.
2. **Long-only in a bull decade.** Shorts do not pass on train+validate (mean R -0.011 / +0.008). If the market turns, gap-up continuation could fail.
3. **Tiny edge per trade** (about +0.05R holdout on all 2,832 gap-up configs; about $30 a trade on A) and a flat 2025.
4. **Volatility is now the problem.** ATR(14) was 440 points over the last 60 sessions but 660-885 over the last 12 (885 on 11-26). A 0.25 ATR stop is
   about $220 a contract at the median and **$443 at 885**, which is 44% of a 25K account's $1,000 trailing floor. With a $250 per-trade cap only ~70%
   of recent sessions would trade, and almost none at today's ATR. Holdout max drawdown of A at 1 MNQ was $1,196, above that floor.
5. **Prop-account results are fragile.** With *assumed* MFFU-25K rules (eval +$1,250 / $1,000 trailing, funded same trailing, withdraw at +$1,000,
   90% split, $85 fee, daily granularity so a best case), A on holdout-only data passes the eval 100% and pays a median $1,082 per account,
   81.7% ever paid. But the four close variants (B-E) pass only 34-97% on the same data, so treat A's 100% as luck of path, not a forecast.
   Real MFFU payout rules (cap, consistency rule) are not in the repo.

## Next step (paper only)
The desk's evaluator (`.claude/skills/mnq-daytrade/setups.py`) checks fixed-time setups; candidate A needs a scanning "first 5-minute close above the
45-minute range between 10:20 and 14:00" rule added and tested against `backtest/miner100k.py` before it can run in the desk/town. Until then it is
research only. Re-run with `python backtest/run100k.py` (about 70 s), `python backtest/dense100k.py`, `python backtest/candidate100k.py`,
`python backtest/robust100k.py`; the data cache builds from `data/NQ_1m.parquet` (gitignored).
