# Fair value gaps + order flow on NQ, 9 years (2026-12-16)

The user's strategy: keep order flow, add fair value gaps, test over ~10 years with a large trade count.

## Data

- **NQ 1-minute OHLCV**, GLBX.MDP3, NQ continuous, 2017-12-01 to 2026-12-15 - **3,152,655 bars**, bought this
  session for **$11.51**. Resampled to 176,176 five-minute RTH bars over 2,295 sessions.
  (10 full years priced at $12.73 against $12.46 of free credit left, so 9 years was bought instead to stay
  inside the credit and off the card. The user already owns the 10-year pull on another machine, unreachable here.)
- **Real aggressor-side delta** for 09:30-10:30 ET, 821 sessions, from the earlier $84.87 pull.

## Trade count, stated plainly

**29,100 trades**, from 35,002 detected gaps (15.3 per session). The user asked for a million. That is not
reachable: 10 years of NQ regular-hours 1-minute bars is only ~1,017,000 bars in total, so a million entries
would mean trading nearly every minute for a decade. A selective setup cannot produce it. The *sample underneath*
the test is large (3.15M bars; the order-flow leg aggregates 67.3M individual trades) - the entry count is not.

## Rule tested

FVG = the ICT three-bar imbalance, confirmed at bar 3's close: bullish when `bar1.high < bar3.low`, bearish when
`bar1.low > bar3.high`. Entry waits for price to trade back to the near edge of the gap (a resting limit),
stop two ticks beyond the far edge, target 2x that risk, flat at 15:55 ET, 1.1 pt round turn.

## A lookahead bug that invented the whole edge

The first run showed +0.90 / +0.55 / +1.25 pt per trade across train / validate / holdout and beat its
random-direction control in all three eras. **It was wrong.** The exit scan began on the entry bar and allowed a
target hit there - but on that bar the favourable extreme can print *before* price dips back to fill the entry, so
the target was being credited for a move the trade was never in. Honouring only the stop on the entry bar:

| | target hits | mean per trade |
|---|---|---|
| with the bug | 9,883 | +0.12 pt |
| corrected | 6,922 | **-1.79 pt** |

**30% of the winners never happened.** Every number below is from the corrected engine. The random-direction
control now sits at ~0 (+0.06 / -0.26 / +0.10 pt, all abs(t) < 0.9), which is what an unbiased pipeline should show.

## Result: the FVG retest loses, and it is not close

Minimum risk 3.3 pt (3x the round turn), so the fee cannot decide the outcome - 19,010 of 29,100 trades:

| arm | train | validate | holdout |
|---|---|---|---|
| all FVG retests | **-1.23 pt** (t -6.16) | **-1.92 pt** (t -5.97) | **-2.40 pt** (t -4.92) |
| random direction (control) | +0.06 (t +0.29) | -0.26 (t -0.80) | +0.10 (t +0.21) |
| long only | -1.13 (t -4.24) | -1.65 (t -4.19) | -2.39 (t -3.68) |
| short only | -1.33 (t -4.47) | -2.23 (t -4.28) | -2.41 (t -3.29) |

This is not a null result - it is a reliably *negative* one, in every era, both directions, with t between -3.3
and -6.2. Raising the risk floor to 8 pt softens it (-0.67 / -1.58 / -1.94) but never reaches zero.

**Why.** A 2R target needs a 33.3% hit rate to break even. The retest achieves **27-32%**. The structure is close
to viable and lands just short, consistently. A different exit (1R, or a trail) is the obvious next variant and
was not tested here.

## Does order flow help? It softens the loss; it does not create an edge

On the 829 risk-filtered trades in the 09:30-10:30 window where real delta exists. The delta used is the
**last bar that closed before entry**, not the entry bar - an earlier version joined the entry bar's own delta,
which is not known at fill time and pushed the agreement rate to an implausible 18%; corrected it is 45.5%.

| arm | validate | holdout |
|---|---|---|
| flow AGREES with the FVG | -0.19 pt (n=146) | -2.58 pt (n=238) |
| flow DISAGREES | -3.30 pt (n=162) | -4.34 pt (n=283) |
| **contrast agree - disagree** | **+3.11 pt** | **+1.75 pt** |
| three size-matched random subsets | -2.76 / -3.12 / -1.95 | -2.44 / -4.12 / -3.06 |

The contrast is positive in both eras, so real flow does carry *some* information about which gaps fail. But the
agreeing trades are still **negative in both eras**, and in the holdout they sit inside the random-control range.
Order flow is filtering a losing rule into a less-losing one. There is no train era for this leg - the tape only
starts 2023-09 - and n is 146 and 238, so this is weak evidence either way.

## Verdict

FVG retests with a 2R target lose on NQ over 9 years, and order-flow confirmation does not rescue them. Both legs
were tested with controls that would have exposed a pipeline bug, and one such bug was found and fixed mid-test.

Reproduce: `research/fvg_engine.py` then `research/fvg_orderflow_test.py`. Data is not in git
(`data/NQ_1m.parquet`, 52.7 MB; re-pull with `tools/get_nq_1m.py`).
