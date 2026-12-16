# Trend + real order flow at the NY open (2026-12-16)

The strategy the user asked for: use the **trend** for direction and **order flow** to confirm the entry. Tested on
the real aggressor-side delta bought this session, with a daily trend filter built from free Yahoo NQ daily closes.

Trend is computed from daily closes **strictly before** each session (`.shift(1)`), so nothing looks ahead:
`t_sma20` (close vs 20-day average), `t_mom5` (5-day momentum), `t_cross` (10- vs 30-day average), `t_prev`
(prior day up/down). Order flow is normalised delta over the signal window. Entry at the next bar's open, exit at the
window end, 1.1 pt round turn. 796 sessions with both datasets; 5 Databento-degraded days excluded.
Eras: train (pre-2025, 317), validate (2025, 244), holdout (2026, 235).

## The design question

"Trend plus order flow makes money" is not the test, because the trend alone might be doing all the work and the
order flow might just be removing trades. So every cell reports four arms: **trend-only**, **delta-only**,
**agree** (trade only when delta confirms the trend - the strategy) and **disagree** (the control). A
random-direction arm runs through the identical pipeline. If order flow confirms trend, **agree must beat
disagree**. `research/nyopen_trend_orderflow.py`.

## Result: order flow does not add to the trend

Mean(agree) - mean(disagree), in NQ points. Positive means order flow added something.

| window | train | validate | holdout |
|---|---|---|---|
| sig 09:30-09:45 -> trade 09:45-10:00 | -0.1 to -0.5 | -1.2 to +0.7 | +3.9 to +7.1 |
| sig 09:45-10:00 -> trade 10:00-10:30 | **+5.7** | +0.3 to +1.5 | **-17.5 to -19.6** |
| sig 09:30-10:00 -> trade 10:00-10:30 | -2.9 | -4.5 to -6.2 | -13.6 to -16.9 |

Mean over all 12 trend x window cells: **train +0.9, validate -1.6, holdout -9.4**. The only window where
confirmation helped in train (+5.7) is the one where it hurt most in the holdout (about -18). Note also that within
that window the contrast is +5.7 for *all four* trend definitions - the split is being driven by delta, not by the
trend, which is what a non-informative partition looks like.

## Why the three "passes" are not findings

Three `agree` arms were positive in train AND validate:

| window | trend | train | validate | holdout |
|---|---|---|---|---|
| sig 09:45-10:00 -> trade 10:00-10:30 | t_sma20 | +1.8 | +4.3 | **-11.6** |
| sig 09:45-10:00 -> trade 10:00-10:30 | t_mom5 | +2.9 | +4.6 | **-7.5** |
| sig 09:45-10:00 -> trade 10:00-10:30 | t_cross | +2.1 | +3.8 | +3.9 |

12 cells were tested and each needs two positive means, so chance alone produces 12 x 0.5 x 0.5 = **3.0 passes.
Three were observed.** That is the expected count when nothing is there. Two of the three then lose in the holdout,
and all three have abs(t) below 0.65 - the surviving one (`t_cross`, +3.9 pt holdout) is a single cell out of twelve
with no statistical separation. Its own `disagree` control earns **+21.8 pt (t +2.11)** in that holdout, i.e. the
trades order flow told you to SKIP did four times better than the ones it told you to take.

The random-direction control makes the scale plain: in window B it earned **+4.3 pt (t +1.35) in train**, more than
any `agree` arm. These magnitudes are noise.

## Also worth stating: the trend filters are not profitable on their own

`trend-only` arms are mostly negative too (e.g. `t_prev` on window B: -4.9 train, +6.4 validate, -21.9 holdout;
`t_mom5` on window A: -0.5, -9.8, +0.1). So the combination fails at both levels - there is no edge in the trend
leg for order flow to confirm, on this window and timeframe.

## What is left

This closes trend-confirmed aggregate delta on the NY open. What remains untested is order flow that 5-minute
aggregates cannot express - footprint / stacked imbalance at price, absorption, resting liquidity - which needs
per-trade tape with bid/ask (`tbbo`, $64/3mo) or book depth (`mbp-10`, $276/3mo) against roughly $12 of free credit
left. Those are a card charge, which the standing rules forbid.
