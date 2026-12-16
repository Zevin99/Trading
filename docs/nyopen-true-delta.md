# New York open: does REAL order-flow delta predict the 10:00-10:30 move? (2026-12-16)

This is the test [`nyopen-orderflow.md`](nyopen-orderflow.md) left open. That study could only use OHLCV stand-ins and
found no edge; it explicitly did NOT rule out real order flow. Real order flow has now been bought and tested.

## Data

Databento `trades` (GLBX.MDP3, NQ.c.0) - every trade with the **exchange-published aggressor side**, 09:30-10:30 ET,
reduced to 5-minute bars. 821 sessions 2023-09-22 to 2026-12-15, **67.4M individual trades / 96.6M contracts**
aggregated into 9,852 bars. $84.87 of Databento free credit. 5 days Databento flagged `degraded` are excluded,
leaving 816 sessions. Sign of the aggressor side was verified from the data, not assumed: delta correlates **+0.66**
with the same-bar price move (`side=B` = buyer aggressed, `side=A` = seller aggressed).

Signal: delta over 09:45-10:00, normalised by that window's volume. Outcome: NQ points from the 10:00 open to the
10:25 bar close. Eras: train (pre-2025, 324), validate (2025, 250), holdout (2026, 242).

## Result: no edge. Same verdict as the proxy, now on real data.

Correlation of the signal with the forward move:

| | train | validate | holdout |
|---|---|---|---|
| **true delta** | +0.020 | +0.007 | -0.045 |
| OHLCV tick-rule proxy | +0.112 | +0.050 | -0.023 |
| same-window price move | +0.127 | -0.047 | -0.081 |

All near zero and the sign is not stable across eras. **Real delta is no better than the proxy it replaced** - on
train it is weaker.

Trading it (enter at the 10:00 open in the direction of delta, exit 10:30, 1.1 pt round turn):

| rule | train | validate | holdout |
|---|---|---|---|
| follow, no threshold | +1.8 pt (t +0.56) | -1.2 pt (t -0.24) | -11.2 pt (t -1.53) |
| fade, no threshold | -4.0 pt (t -1.27) | -1.0 pt (t -0.21) | +9.0 pt (t +1.23) |
| follow, abs(delta) >= 0.05 | +3.2 pt (t +0.54) | -0.4 pt (t -0.03) | +5.5 pt (t +0.34) |

Nothing is positive in train AND validate. No abs(t) reaches 1.6. Thresholds above 0.05 leave 2-4 sessions - noise.

Mean forward move by delta tercile - monotonic on train+validate, destroyed on holdout:

| tercile | train+validate | holdout |
|---|---|---|
| low | -4.4 pt | +7.1 pt |
| mid | -1.0 pt | -16.9 pt |
| high | +4.3 pt | -15.3 pt |

For scale: the forward move has sd 83 pt, so the standard error of a mean over 250 sessions is 5.3 pt. The
train+validate tercile spread (8.7 pt) is barely over one standard error. The holdout ordering is not even monotonic.

## What this does and does not rule out

**Ruled out:** that window-aggregate aggressor-side delta over 09:45-10:00 predicts the next 30 minutes on NQ. The
"we never tested real order flow" caveat in the earlier study is now closed, and the answer is the same.

**NOT ruled out,** because 5-minute aggregates cannot express them: footprint / stacked imbalance at price, absorption
(size trading into a level without it moving), resting liquidity and iceberg behaviour. Those need per-trade tape with
bid/ask (`tbbo`) or book depth (`mbp-10`), not bars. Pricing from this session: NQ `tbbo` 3 months = $64, `mbp-10`
3 months = $276 - against ~$12 of free credit left. Those are a card charge, which the standing rules forbid.

## Reproduce

`research/nyopen_true_delta_test.py` against `data/orderflow_nyopen_5m_NQ_signed.csv` (not in git - the CSV was
delivered to the user; re-pull with `tools/get_orderflow_window.py`).

## Follow-up: the user's original window (09:45-10:00 as the TRADE window)

The test above used 09:45-10:00 as the *signal* window. The original spec had it as the *trade* window, so it was
re-run that way: signal = delta over 09:30-09:45, entry at the 09:45 open, exit at 10:00. (Delta over 09:45-10:00
cannot be used to trade 09:45-10:00 - that is lookahead and would manufacture an edge.) Three more
signal/outcome splits were run alongside it. `research/nyopen_delta_window_grid.py`, 816 sessions, 1.1 pt round turn.

| signal -> trade | corr train / validate / holdout | follow: train / validate / holdout |
|---|---|---|
| 09:30-09:45 -> **09:45-10:00** | +0.032 / -0.003 / +0.126 | -1.3 / -1.6 / +1.9 pt |
| 09:30-09:45 -> 09:45-10:30 | -0.015 / -0.004 / +0.030 | -2.8 / -7.2 / +0.8 pt |
| 09:30-10:00 -> 10:00-10:30 | -0.012 / -0.001 / -0.078 | -2.5 / -4.4 / -9.6 pt |
| 09:45-10:00 -> 10:00-10:30 | +0.020 / +0.007 / -0.045 | +1.8 / -1.2 / -11.2 pt |

**Same verdict in every window.** No correlation exceeds 0.13, no abs(t) reaches 1.6, and nothing is positive in train
and validate together. The one number that looks interesting - holdout +0.126 on the user's window - is in the era
*not* used for selection while train and validate are flat, which is the signature of noise, not of an edge that was
found and then confirmed. Its terciles invert accordingly (low tv +3.1 / ho -16.3, high tv +0.8 / ho +16.1).

Moving the window does not rescue the signal, because what fails is upstream of entry and exit: aggregate delta does
not carry directional information about the next 15-45 minutes on NQ.
