# Prop Pimpin' (built as TradeDesk.exe)
Paper-trades four NQ strategy books on live (delayed) quotes against simulated MyFundedFutures Builder 25K accounts:
FVG 5m, FVG 1m, Supertrend 5m, Order Block 5m. Fees ($1.80 round turn) and slippage (2 ticks on market legs) included.

- **Learns from every trade:** per-book journal; a condition is blocked only after 20+ trades and losses beyond chance (t <= -2). Blocked trades are still tracked, so wrong rules get lifted.
- **Improve strategy:** searches 9 years of NQ history for that book's strategy family; you choose whether to adopt.
- **Live section:** locked until a book's paper record passes the gate (30+ trades, 10+ days, net profit, PF >= 1.3, drawdown < $600, never blown). Broker order routing is NOT built yet; nothing sends orders.
- **Browser:** a second window docked on the right with Vest Markets, MyFundedFutures and Topstep. Logins are kept in `browser_profile/`.

Run: download the Windows build (TradeDesk-windows artifact) and double-click `TradeDesk.exe`, or `pip install -r requirements.txt && python app.py`.
`tools_seed.py` rebuilds `seed_strategies.json`.
