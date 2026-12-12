# Backtest prompt (paste into Claude Code in your bot folder)

I want to backtest the 5 rules in RULES.md. Treat this as a test of whether the idea
has an edge, not as a request to make it look good.

Data: [your futures price data file or source, 5-minute bars]. Use only data available
at each bar (no lookahead).

Hold-out: split the data BEFORE testing. Develop and tune on everything except the
most recent year (the hold-out). Do not look at the hold-out until I say the rules are
final, then run it exactly once and report it separately.

Report, for both the tuning period and the hold-out:
- number of trades, win rate, average win, average loss, profit factor
- total return, max drawdown, worst day, worst losing streak
- results with realistic costs (commissions, slippage of at least 1 tick each side)
- the same stats for simply holding the index over the same period
- how many days the 2.5% daily loss rule would have stopped trading

Also run the rules against the firm's own limits: would this have broken the MyFundedFutures 25K
(Rapid, Rapid EOD and Builder) trailing max loss ($1,000) on any day or run of days? Show the dates.

Tell me plainly if the sample is too small to mean anything, and what to change next.
Do not change the rules yourself. Suggest changes and wait.
