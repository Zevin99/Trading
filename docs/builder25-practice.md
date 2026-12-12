# MFFU $25K Builder: practice runs (candidate A, MNQ)

Scripts: `backtest/builder25_practice.py` (real history), `daybot/builder25_mc.py` (Monte Carlo from your own win rate / R:R).
Also in the repo from the first (mistaken $50K) attempt: `backtest/eval50k_practice.py` (shared path and sizing helpers).
Fee assumed $150 per attempt. Keep-alive trade assumed so the 7-day inactivity close never happens (candidate A trades 21% of sessions).

| Version | Era | Starts | Pass | Blown | Pass->paid | Funded blown | EV per $150 |
|---|---|---|---|---|---|---|---|
| V1 (10 MNQ eval / 4 MNQ funded) | 2016-2025 | 820 | 48% | 52% | 51% | 75% | +$281 |
| V2 (cushion sizing, max 10 / 1 MNQ funded) | 2016-2025 | 820 | 73% | 0% | 70% | 0% | +$739 |
| V2 | starts 2016-2023 (era candidate A was picked on) | 677 | 80% | 0% | 67% | 0% | +$863 |
| V2 | starts 2024-01..2025-11 | 156 | 36% (64% still open, data ends) | 0% | 100% | 0% | +$130 |
| V2c (stop capped 125 pt) | hold-out starts 2025-12..2026-11 | 84 | 35% (rest open) | 0% | 48% | 86% | -$87 |
