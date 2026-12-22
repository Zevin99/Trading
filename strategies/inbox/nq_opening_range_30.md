source: tested in a separate Claude session (own backtester, checked trade by trade against QuantConnect's open-source LEAN engine)
market: NQ / MNQ
claims: 2018-2026, 1 MNQ, about 7 ticks of slippage per fill: 2,244 trades, 45% wins, +$12,676, worst drawdown $8,589, t = 1.05. 2018-22 flat (+$644), 2023-26 +$12,032. Not proven.
picked from: about 115 setups on ES and NQ (24 opening-range, 8 noise-area, 12 VWAP-fade, 48 fair-value-gap, plus re-sized noise-area versions). The 30-minute range was noticed after seeing the 2023-26 results, so those years are NOT unseen data for it.

# NQ 30-minute opening-range breakout
- Timeframe: 1-minute bars (trade-desk/engine/orb30.py does the same on 5-minute bars)
- Range: high and low of 09:30-10:00 ET
- Entry: stop order one tick beyond each edge, first one filled cancels the other, none after 12:30 ET, one trade a day
- Stop: the opposite edge. If the entry bar also touches the stop, count a loss
- Target: none. Out at 15:55 ET
- Skip early-close days
