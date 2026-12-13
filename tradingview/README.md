# TradingView scripts

Paste into Pine Editor -> Add to chart. Use **MNQ1!** (or NQ1!) on the **5-minute** chart. All three are Pine v6 and
compile clean against TradingView's compiler.

| file | what it is |
|---|---|
| `candidate_a.pine` | **Indicator.** Draws the rule only: opening-range box, green BUY label and entry line, red stop line, red exit label. No backtest. |
| `candidate_a_strategy.pine` | **Strategy.** The same rule with the Strategy Tester: net profit, win rate, trade list. 1 MNQ, $0.62/side, 1 tick slippage. |
| `candidate_a_mffu.pine` | **Strategy + MFFU 25K Builder account.** Everything above, plus the account tracked bar by bar: the $1,000 EOD trailing floor that locks at +$100, the $600 soft daily pause, the 20-micro cap, the $1,500 target, and cushion-based sizing. On-chart panel shows balance, floor, cushion, distance to target, days used and next position size. |

## The rule (all three)

Gap up more than 0.15% at 09:30 -> take the high of 09:30-10:15 -> buy when a 5-minute bar CLOSES above it, with the close
between 10:20 and 14:00 -> stop at 0.25 x daily ATR(14), capped at 125 points -> flat at 15:55. Long only, one trade a day.

## Known limits

- **TradingView serves only ~90 days of 5-minute bars**, so the account panel never completes a full evaluation. Over that
  window the rule takes about 11 trades. The 10-year numbers come from the local backtest in `backtest/`, not from here.
- **Position size stays at 1 micro** in practice. The $1,000 trailing floor keeps the cushion near $1,000 the whole way up,
  and a 125-point stop costs ~$325 at the 1.3x worst-case multiplier, so 0.35 of the cushion buys exactly one contract.
  That is correct behaviour, not a bug - it is also why passing takes so long.
- The gap is measured against the previous **cash** close (the 15:55 bar), rebuilt bar by bar, not the daily close, which
  for futures is the 17:00 settle.
- Alerts: add an alert on the strategy and choose **order fills**. Pine's `alertcondition` does nothing inside a strategy.

Edge is small and unproven forward. Paper only.
