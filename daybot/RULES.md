# Strategy rules (DRAFT v1 - written from the video example, NOT yet tested, waiting for your review)

Market: MNQ (Micro Nasdaq-100 futures), 5-minute bars, New York time. Both sides are defined; the backtest reports long and short separately.

1. ENTRY (fair value gap return, 5-minute close confirms)
   - Window: bars between 9:35 and 11:00 NY. One setup at a time.
   - A bullish FVG forms when candle 1's high is below candle 3's low, and candle 2 is a strong up bar (body at least 1.0x the 14-bar average body). The gap is candle 1 high (bottom) to candle 3 low (top). Bearish is the mirror.
   - The gap must lie inside the day's range so far (above the day's low and below the day's high since 9:30).
   - Price must later trade back into the gap (a bar's low goes at or below the gap top for a long).
   - ENTER LONG at the close of the first 5m bar after that touch that closes back ABOVE the gap top without any bar having closed below the gap bottom. Short is the mirror.
   - A gap not touched within 12 bars (1 hour) is dropped.
2. STOP: 1 tick beyond the far side of the gap (below the gap bottom for a long). If the stop is more than 125 points away, skip the trade.
3. TARGET: 2R. Anything still open is closed at 15:55.
4. SIZE: risk at most $250 per trade (1% of 25K): contracts = floor(250 / (stop points x $2)); if that is 0, skip. Max 3 trades a day; stop for the day at -2.5% (-$625).
   NOTE: MFFU 25K has a $1,000 trailing max loss, so four full-size losers would end the account. The backtest also reports a smaller-risk variant ($100 per trade).
5. DO NOT TRADE: FOMC, CPI and NFP days; days with missing or short data; before 9:35 or after 15:45; when in doubt.

## Always true (enforced in guardrails.py, not here)
- 1% max risk per trade, 2.5% daily loss then done for the day
- No data or stale data = no trade
- Execution lock must be open (it is set to none)
- When in doubt, sit out
