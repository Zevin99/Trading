---
name: crypto-strategy-search-dec2026
description: "Dec 2026 crypto strategy search for the Vest perps bot — pairs dead, cross-sectional momentum is a real but DECAYING factor, and nothing fits the $10 max-loss"
metadata:
  node_type: memory
  type: project
  originSessionId: 3c6343d0-6a62-4a2b-82ba-90cdf0b0f457
  modified: 2026-12-06T07:36:54.520Z
---

After the Vest $500/$10 account blew (see [[vest-blow-postmortem]]), the user said "keep working on the strategy." Did a thorough, validated search (out-of-sample + grid + flip test, not cherry-picked). Scripts in `crypto-perps-bot/`: `pairs_backtest.py`, `cross_sectional.py`, `confirm_xsmom.py` (data = live Coinbase via ccxt; hourly caps at ~300 days, daily ~1900 days/5y). Extends [[crypto-perps-dock]] and the discipline in [[strategy-research-2026-11]].

**What's DEAD (no out-of-sample edge):**
- Single-coin trend (intraday) — loses in chop (prior work, `fast_backtest.py`).
- Single-coin mean-reversion (RSI, z-score) — fails both-coin/both-half (prior, `refined_meanrev.py`).
- **BTC/ETH pairs (ratio reversion)** — `pairs_backtest.py`: 0% of 30 grid combos positive OOS; the ETH/BTC ratio TRENDED in 2025 so fading it lost -30% to -50% everywhere. Dead.

**The one REAL factor — but decaying:** cross-sectional momentum (daily, 8-coin basket BTC/ETH/SOL/DOGE/LTC/BCH/LINK/ADA), long top 30% / short bottom 30%. Best combo = **14-day lookback, weekly rebalance**: full-period Sharpe +0.54, +78% over 5y, maxDD -24%, ann.vol 28%; positive in BOTH halves (IS +0.56 / OOS +0.50); flip test passes (reversed -0.95). BUT year-by-year it DECAYED: 2022 +8%, 2023 +48%, 2024 +32%, 2025 +6%, **2026 -20% (Sharpe -1.18, its worst year)**. Short lookbacks (7-14d) were the positive pocket; 30-90d all failed. Overall grid only 33% OOS-positive (below the 50% noise line), so it's a weak/fragile factor, currently losing.

**Why none of it helps the Vest $10 account (the real blocker):** the $10 max-loss is 2% of $500 = one candle. For the cross-sectional factor (24% strategy maxDD), the survivable gross exposure that keeps drawdown within the $7 soft stop is only ~$29 -> ~$4/yr expected. And it needs 8 coins; the bot wires only BTC/ETH/NQ, and Vest's tradeable set is narrow. CONCLUSION: there is NO strategy that is both currently-working AND deployable on a $500/$10 account. The max-loss rule, not the strategy, is the binding constraint (consistent with the earlier EV finding: ~$3-8/yr at survivable size).

**Where the cross-sectional factor COULD live (if pursued):** a looser-drawdown, bot-friendly, multi-coin account — e.g. the user's My Funded Perpetuals accounts (5% STATIC floor = real budget, documented REST API so no browser hack, more coins). 24% strategy DD scaled to a 5% account floor = ~0.2x gross, reasonable. BIG caveat: it's negative in 2026, so deploying now = deploying a decayed edge in its worst year; would want evidence the decay is regime before risking real money. Not recommended to auto-deploy as-is.

**BUILT (Dec 2026, user said "build it"):** `crypto-perps-bot/mfp_xsmom.py` — market-neutral cross-sectional momentum on MFP's REST API (reuses `mfp_bot.py`'s client + risk guards; MFP returns REAL positions each cycle so the Vest ledger-drift blow can't recur). Signed long/short rebalance that does close-then-open on a direction change (never a naked flip); 5/5 `selftest` pass. Modes: decaycheck / selftest / universe / plan / run (--live --i-understand). Knobs: XS_LOOKBACK(14) XS_FRAC(.30) XS_REBAL_DAYS(7) XS_GROSS(.20) XS_BAND(.25) XS_MIN_SHARPE(.30) XS_GATE_DAYS(365) XS_UNIVERSE. **DECAY GATE:** `run --live` backtests the live config first and REFUSES to arm unless trailing last-365d Sharpe>=0.30 & ret>0 & last-180d ret>0. As of 2026-12-05 the gate FAILS and BLOCKS live: last-365 -16.3% (Sharpe -0.86), last-180 -14.8%, last-90 -13.0% (worsening). So the bot is built and safe but will not trade until the factor recovers. `decaycheck` needs no API key (Coinbase only); `plan`/`run` need FP_API_KEY. Not armed; no scheduled task created.
