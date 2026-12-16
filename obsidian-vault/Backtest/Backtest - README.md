---
title: "Backtest - README"
tags:
  - trading
  - backtest
source: backtest/README.md
date: 2026-12-16
---

# backtest/ — real-data backtester

Replaces the old QQQ-proxy TradingView runs with a local, honest backtest over **your own
Databento data** (MNQ futures day-trading and crypto perps). No network, no API key — it
reads local files only.

## Quick start

```bash
# daily mean-reversion (crypto / equities), notional sizing
python backtest/run.py rsi2 data/BTC-USD-1d.csv

# NY-open opening-range breakout (futures), 1 MNQ contract, real commission
python backtest/run.py orb data/MNQ-1m.dbn.zst --contracts 1 --mult 2 --fee-per-unit 0.62

# write an equity curve for charting
python backtest/run.py rsi2 data/BTC-USD-1d.csv --out data/rsi2_btc.json
```

`python backtest/run.py` with no args prints the full option list.

## Pieces

| file | what it does |
|------|--------------|
| `loader.py` | reads `.dbn`/`.dbn.zst` (Databento) or `.csv` → one UTC-indexed OHLCV frame. Auto-detects columns; rescales 1e-9 fixed-point prices. |
| `engine.py` | direction-driven (-1/0/+1) mark-to-market backtest with fees + slippage. Opens/closes at the bar close on a direction change (matches the Pine `process_orders_on_close`). |
| `strategies.py` | `rsi2` (Connors RSI-2 long-only daily) and `orb` (NY-open ORB short with ATR trailing stop, flat by close). Indicators use Wilder RMA like TradingView. |
| `run.py` | CLI: pick a strategy + data file, print an honest report, optionally dump the curve. |
| `test_bt.py` | offline self-tests (engine math, loader parsing, both strategies on synthetic data). `python backtest/test_bt.py` → 11/11. |

## Getting your Databento data in

The files live on your **other local PC**. Two ways to get them here:

1. **Connect that PC (recommended).** In the Claude desktop app on that PC:
   Settings → Claude Code → Remote Control, and share the folder that holds the
   Databento files. Then I can attach it and read them directly.
2. **Drop files under `data/`** in this repo (gitignored — never committed). Either the raw
   Databento `.dbn`/`.dbn.zst` exports, or CSVs with `ts_event,open,high,low,close,volume`.

### What to export

- **MNQ futures (day-trading, do first):** schema `ohlcv-1m` (or `ohlcv-1s`), dataset
  `GLBX.MDP3`, symbol `MNQ.v.0` (front-month continuous) or the specific contract. A few
  months of 1-minute bars is plenty to start.
- **Crypto perps:** `ohlcv-1m` or `ohlcv-1h` for the perp you trade. Daily (`ohlcv-1d`) is
  enough for `rsi2`.

Reading `.dbn` files needs the Databento Python package (one-time, no network for reading):

```bash
pip install databento
```

CSV input needs nothing beyond pandas.

## Honesty notes

- Fills are **close-based**: an exit triggers on the close that breaches a level, not
  intrabar — so stops are modeled conservatively (worse than a touch fill).
- `profit_factor` prints as empty/`None` when there are no losing trades (undefined).
- Set `--fee-per-unit`, `--fee-bps` and `--slippage-bps` to your real costs; they default
  to 0, which flatters results. MNQ is ~$0.62/side; set it.
- Past backtest performance is not a prediction. These are the same two edges the farm
  trades, tested on your data so the numbers are yours, not a QQQ stand-in.

## 10-year ES/NQ data and the ORB study

`data/ES_5m.csv` / `data/NQ_5m.csv` (columns `ts,o,h,l,c,v`, unix seconds UTC; from
`get_databento.py`, Jan 2016 - Nov 2026) load as-is: `python backtest/run.py orb data/NQ_5m.csv --contracts 1 --mult 2 --fee-per-unit 0.62`.
NQ prices are MNQ prices (MNQ is 1/10 the dollars per point, so `--mult 2`). `data/` is gitignored.

`orb_study.py` tests the `mnq-daytrade` setup (opening-range breakout, stop at the range midpoint or
far side, 1R/2R target, flat 15:55 ET) over the full history with costs and slippage, in-sample
(2016-2020) vs out-of-sample (2021+), printing the whole 24-config grid:

```bash
python backtest/orb_study.py data/NQ_5m.csv
```

Result on NQ, 1 MNQ, $1.24 RT fees + 1 tick slippage each way: the default stop-at-range-midpoint has no
reliable edge (avg R -0.04..-0.09 in 2016-2020, +0.01..+0.06 in 2021+). Only 2 of 24 configs are
positive in both halves (long only, stop at the far side of the range, 2R: avg R +0.03 / +0.07).
With 24 configs tried, treat that as weak evidence, not an edge.

## The miner (`miner.py`) — telling edge from luck

`backtest/miner.py` grid-searches simple named intraday rules (opening-range breakout, open
momentum, VWAP, prior-day break, a long-only control) × entry time × gap/trend filter × ATR stop
× R target × holding exit, over the full ES/NQ history, and scores each on a TRAIN half (pre-2022)
and a held-out TEST half (2022+). Costs, slippage and the usual both-touch=stop pessimism are in.
It sizes to a fixed $ risk/trade (MNQ $2/pt, MES $5/pt). The gap/trend thresholds use train only.

```bash
python backtest/miner.py data/NQ_5m.csv data/ES_5m.csv --out backtest/out/miner.parquet
```

What it reports, and why it's honest about multiple testing (numbers from the corrected run, see the note below):
- With a **Bonferroni** bar (t ≥ ~4.5 for 7,200 tests), **0 configs survive** on either symbol — no
  single rule is individually "proven," and the highest TEST t-stats belong to rules that *lose* in
  2016-2021 and only work post-2022 (regime luck, not edge).
- Fairer middle ground — profitable in **both** halves with PF > 1.1:
  **NQ 10.5% of configs (756 of 7,200) vs 0.8% for random strategies (~13× noise); ES 2.0% vs 0.0%.**
  So there is a modest signal on NQ — concentrated in a few families, not a single magic setting.
- The robust NQ cluster (positive and t ≥ 1.5 in **both** halves) is 31 configs (ES: 1), written to
  `backtest/finalists_reproduced.csv`. By family: **11:00 `orb15+` on big-gap days (10 configs)**,
  **09:45 `orb15+` with the trend (7)**, **11:00 `mom_open+` with the trend (5)**, then singles. Three
  of them are wired into `mnq-daytrade` as paper-only setups (see `.claude/skills/mnq-daytrade/setups.json`)
  and `test_setups.py` proves the live evaluator takes the same trades and books the same P&L as the miner
  on all 2,770 sessions.

**Correction.** An earlier version of this file said "NQ 7.9% vs ~0.2% (~40× noise), 35 robust configs,
centred on 09:45 `orb15+`". That run had two flaws, both fixed in `miner.py`: (1) the gap-filter threshold was
a fixed number of points, so as NQ rose from ~4,000 to ~26,000 "big gap" became true on 74-90% of days (it is
now a percent of the prior close, train median); (2) **lookahead** — the daily ATR and 20-session mean used
the session being traded, so the stop and trend filter knew that day's range and close (both are now shifted
one session). Those numbers are superseded; the ones above are the corrected ones. I did not re-check the
claim that the family matches your uploaded `finalists.csv` after the fix.

Caveats: NQ's edge is long-biased across a decade-long bull, so some of the 10.5% is beta, not skill; the
test half (2022+) contains one bear year; the strongest single config still fails Bonferroni; and in-sample
selection of a "best" rule will overstate live results. Paper-trade any pick and size small.


## 100k search (1-minute bars, train / validate / holdout, paired control)
`data1m.py` -> `miner100k.py` (numba) -> `run100k.py` (120k configs, ~70 s) -> `dense100k.py` -> `candidate100k.py` -> `robust100k.py`.
Findings, caveats and the candidate (long opening-range break on gap-up days, held to the close) are in `docs/mnq-100k-search.md`.
`finalists_100k.csv` lists the 582 configs that passed the gate on train+validate (holdout columns are for checking, not selection).

`prop_mffu25.py` simulates a 25K MyFundedFutures account (Rapid, Rapid EOD, Builder) with the OFFICIAL rules on the real 1-minute paths (intraday
trailing drawdown including unrealized profit, eval target and consistency, $1,100 buffer, payout caps and splits). `test_prop_mffu25.py` checks the
account state machine on hand-worked days. The eval price is NOT on the help pages (the script uses $109) - see `docs/mnq-100k-search.md`.
