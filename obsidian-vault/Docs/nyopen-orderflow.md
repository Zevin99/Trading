---
title: "nyopen-orderflow"
tags:
  - trading
  - docs
source: docs/nyopen-orderflow.md
date: 2026-12-16
---

# New York open 09:45-10:00, 5-minute bars, order-flow proxy (2026-12-16)

User's spec: look for an edge in the 15-30 minute window after the New York open, on the 5-minute timeframe,
using order flow to trigger the trade.

## Data limit, stated first

The available NQ data is **1-minute OHLCV only** (open, high, low, close, volume). There is no bid/ask, no
trade-by-trade tape and no book depth, so TRUE order flow cannot be computed: no real delta, footprint, absorption
or book imbalance. What was tested are the standard OHLCV stand-ins:

- **tick-rule delta** - each 1-minute bar inside the window counts its volume as buying if it closed up on the prior
  minute, selling if it closed down (Lee-Ready tick rule, the usual proxy for signed volume), then normalised by
  window volume so it runs -1 to +1
- **CLV money flow** - ((close-low)-(high-close))/(high-low) x volume, summed over the window
- **relative volume** - window volume over its median across the prior 60 sessions

Entry fills at the 10:00 open plus slippage, so nothing uses information from after the decision.
2,577 usable sessions: train 2016-2020 (1,148), validate 2021-2023 (727), holdout 2024+ (702, not used to select).

## Result: no edge found

144 settings tested (2 proxies x 3 thresholds x follow/fade x 2 stop sizes x 3 targets x 2 hold times).
**0 of 144** were positive in train AND validate with a train t-statistic above 1.5.

The reason is upstream of the entry and exit choices: the proxy does not predict the subsequent move.

| horizon after 10:00 | train | validate | holdout |
|---|---|---|---|
| 30 minutes | +0.018 | +0.020 | +0.051 |
| 2 hours | +0.001 | +0.058 | +0.051 |
| to 15:55 | -0.008 | +0.046 | +0.082 |

Correlations between the order-flow proxy and the forward move. All are near zero, and the sign is not even stable
across eras (train is negative to 15:55, validate and holdout positive).

Mean move to 15:55 by order-flow decile (train+validate) is flat and non-monotonic: the most negative decile averages
**+0.015 ATR** and the most positive **+0.035 ATR**, with decile 5 at **-0.053** and decile 4 at **+0.074**. There is no
ordering. For scale 1 ATR is about 209 points, so these differences are a few points and a round turn costs about 1.1.

## What this does and does not rule out

Ruled out: a tradeable edge from a volume-derived order-flow proxy on this window and timeframe, with these exits.

NOT ruled out: real order flow. Genuine delta needs bid/ask or trade-level data (Databento MBO/MBP-1 or TBBO for
GLBX.MDP3). Absorption, stacked imbalance and resting-liquidity signals cannot be approximated from 1-minute bars at
all. If the strategy depends on those, the data has to come first - the test above cannot stand in for it.
