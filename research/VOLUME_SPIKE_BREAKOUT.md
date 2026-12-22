# Volume spike breakout on NQ: test results

**Data:** Databento NQ, 1-minute bars, Dec 2017 to Dec 2026. Regular hours only, 2,295 sessions.

**Costs:** 0.9 points fees per round trip, plus 0.5 points slippage on every market fill.

**Variants tested:** 6,480. They combine:
- 1m and 5m bars;
- spike size 1.5×, 2×, 3× or 4× normal volume, where normal is either the last 20 bars or the same time of day over 20 sessions;
- breakout lookback 10, 20, 30 or 60 bars;
- follow or fade the breakout;
- stop beyond the spike bar, 1 ATR or 2 ATR;
- target 1R, 1.5R, 2R, 3R or none;
- time window all day, first hour or after 10:30.

A no-volume-filter control was run alongside.

## Strict verdict: NOT VALIDATED
- **Chance bar:** for 6,480 tests it is t ≥ 4.19. No variant cleared it on the train years (2017–May 2023).
- **Volume filter:** the median variant loses about 1.7 points per trade, with or without the volume filter.
- **Fading breakouts** is worse than following them.

## Watch list: a consistent cluster (found after looking at all years)
**The rule:**
- 5-minute bars, after 10:30 ET.
- The bar's volume is at least 3× the median for that time of day.
- The bar closes beyond the last 30 bars' high or low.
- Follow the breakout.
- Stop beyond the spike bar; target 3R; flat by 15:55.

**Results:**
- 660 trades over 9 years, 41% wins, +10.2 points per trade after costs, t 2.7.
- 8 of 10 years positive; 2020 was −$593.
- Neighbouring settings (3×–3.5× spike, lookback 10–60, target 2–4R) are also positive, mostly t 2–2.8.
- 2.5× and 4× spikes are clearly weaker.
- About 90% of the trades are shorts, mostly selling climaxes, so this is not just the bull market.
- Most of the profit comes from volatile years: 2022 and 2025.

**Size and drawdown, on 1 MNQ:**
- About $13.5k over 9 years.
- The worst drawdown was $1,718, which is larger than the MFFU 25K's $1,000 trailing limit.
- A simulated fresh MFFU account was blown in 2 of 26 start dates.

**Caveat:** t 2.7 after 6,480 tries is consistent with luck. Treat this as paper-only until it has proven itself on new data.

## Update, 2026-12-22: checked on 2010-2017
NQ data for June 2010 to November 2017 was bought after these rules were fixed, so nothing was picked on it.
- **Prices scaled to today's level, same costs:** 1,210 trades, +0.5 points per trade, t 0.25, 4 of 8 years positive. That is about zero.
- **Original prices, today's costs in points:** -0.30R per trade, 0 of 8 years positive (costs weigh far more at 1,800-6,300).
- **Original prices, no costs at all:** +0.04R per trade, t 0.84.

The 2017-2026 result did not repeat. Treat the edge as probably luck.
