source: "candidate A" from the 120,000-version search in the older chats (backtest/miner100k.py, prop_mffu25.py)
market: NQ / MNQ, long only
claims: 2018-2026, 1 MNQ: 528 trades, 55% wins, +$16,611, worst drawdown $1,524, +0.25R a trade. 2024-26, which it was not picked on: +0.20R (t 2.24). ES, same rules: +0.13R (t 2.47).
picked from: 120,000 versions, on 2016-2023. 2010-2015 was never used to pick it.

Exact rules and code: strategies/ports/gap_up_range_45.py
- 09:30 ET open more than 0.15% above the previous regular close; skip the session where the contract rolls
- From 10:15 to 14:00 ET, a 5-minute close above the 09:30-10:15 high: buy the next minute's open
- Stop 0.25 x 14-day ATR, no target, out at 15:55, one trade a day
