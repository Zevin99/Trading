# Day Trader skill pack (vendored)

11 Claude skills from https://github.com/Jakeschincariol/day-trader-skill (MIT, commit `3d0f4ef`),
copied unmodified into `.claude/skills/` so Claude Code in this repo exposes them as plain
`/trader-scanner`, `/trader-timemachine`, `/trader-risk`, ... Licence: `.claude/skills/LICENSE-day-trader-skill`.

Flow: scanner → news → entry → exit → timemachine → budget → risk → broker (alerts while open).
Everything is written to `trader/` in the repo root (gitignored).

## First run
```bash
mkdir -p trader && cp .claude/skills/trader-budget/config.example.json trader/config.json
# edit trader/config.json: budget, max loss, and "sec_user_agent": "Your Name you@example.com"
python3 .claude/skills/trader-scanner/scan.py orb --at 10:15
```

## Fit with this repo's rules
- **Paper by default** (`"paper": true`). Keep it that way; live stays behind the farm's explicit flags and `runtime/TRADING_HALTED`.
- `/trader-broker` only ever sends an order after `/trader-risk` passes it and you type yes, via an Alpaca MCP connector you configure yourself. Nothing here is called by Jarvis, which still only answers.
- Scope: **US equities from free Yahoo/Nasdaq data.** It does not cover Topstep futures (MNQ) or crypto perps; those backtests stay in `backtest/`.
- `/trader-timemachine` is a reality check from the last ~60 days, not a prediction.
- Keys/emails live in env vars or the gitignored `trader/config.json`, never committed.

Upstream tests (offline, 315): clone the upstream repo and run `python3 -m unittest discover -s tests`.
