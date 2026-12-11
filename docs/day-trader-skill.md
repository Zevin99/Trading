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

## MNQ-only day trading

Per the trading focus, day trading is narrowed to **MNQ** (Micro E-mini
Nasdaq-100 futures, CME; $2.00/point, 0.25 tick). The equity scanner/budget/
risk/broker skills don't fit a futures contract, so a dedicated module wraps the
parts that do:

- `.claude/skills/mnq-daytrade/` — `mnq.py` (`signal`/`plan`/`odds`/`size`/`run`/`desk`),
  `setups.json` + `setups.py` (the mined setups and their evaluator), `events.py` (the desk event log),
  `mnq.config.json` (copy into `trader/`), `SKILL.md`, `test_mnq.py`, `test_setups.py`.
- Reuses `trader-entry` + `trader-exit` for the signal/plan and the
  `trader-timemachine` engine for the odds; adds MNQ contract sizing + Topstep
  risk (trailing drawdown, daily-loss stop) aligned with the farm's 50K combine.
- Data: `MNQ=F` (or `NQ=F`, cleaner) from Yahoo; 09:30 ET RTH opening range.
- Paper by default, honours `runtime/TRADING_HALTED`, never places an order —
  futures route through Topstep/Tradovate by hand.

```bash
python3 .claude/skills/mnq-daytrade/mnq.py run                 # during RTH: signal->plan->odds->size
python3 .claude/skills/mnq-daytrade/mnq.py run --plan-ahead --entry N --or-high N --or-low N
python3 .claude/skills/mnq-daytrade/mnq.py desk --setup nq_1100_orb15_long_biggap   # a mined setup, each step an agent
python3 .claude/skills/mnq-daytrade/test_mnq.py               # 9 offline sizing tests
python3 .claude/skills/mnq-daytrade/test_setups.py            # evaluator tests + day-for-day match with the miner
```

Network: the market-data hosts live on the personal `trading-data` cloud
environment (Yahoo, Nasdaq, SEC, House Clerk, Stooq, NYSE), not the Default.

### MNQ panel in Jarvis

`http://127.0.0.1:8788/mnq` (linked from the Jarvis home page) shows the latest sized
ticket (contracts, stop/target dollars, Topstep floor room, BLOCK reasons), the Time Machine
odds and the kill-switch state, refreshing every 5 s from `GET /api/mnq`. It is read-only and
reads the files `mnq.py` writes under `trader/`. If the stored odds were run for a different
plan than the current ticket, the page says so instead of showing them as if they applied.

### The desk in the Christmas Agent Town

`mnq.py desk` logs one event per step to `trader/mnq_events.jsonl` (who, what they did, the message, which
building). Jarvis serves them at `GET /api/mnq/events?after=N`, and the town (`/town`) acts them out: Jarvis opens
the desk at HQ, Sam pulls the NQ bars and features at the Archive, Max reads the signal and writes the plan in the
Foundry, Quinn (the quant, added for this) replays 10,000 sessions, Mia writes the ticket in the Studio, Iris checks the
risk at HQ and Rudy hands it over at the Dispatch Tower — the sleigh launches only on a READY ticket. Every message is built
from a number that step computed. In the hosted artifact (no Jarvis behind it) the same town replays two **recorded** real runs
embedded at build time (`farm/web/town/src/mnq_run.json`, written by `farm/web/town/embed_run.py`) and labels them as recorded.
The agents also **talk to each other**: every hand-off is a short exchange. The sender says its real result ("→ Max · …" in
the channel feed), an arc links the two, and the receiving agent answers with a line built from the same numbers (Max: "a 0.30 ATR
stop is 217 points here"; Mia: "the stop comes first 11% of the time, so I size on the stop: $435 a contract"; Rudy: "the gate stays
shut"). Replies are logged in the event (`reply`), so the recorded and live runs carry them. In the hosted demo, idle agents also
hold short two-way chats, clearly the simulated kind like the rest of the demo chatter.
**In their own words (Claude).** When a Claude brain is connected (the artifact viewer's capability in the hosted demo, or
Jarvis' `/api/ask` with a key on the server), the receiving agent answers a hand-off in its own words instead of the scripted
line, and idle agents hold short open chats (4-5 lines, at most 8 chats per page load, only while the tab is visible). The model
only writes text; it cannot act on anything. Every figure in a line must appear in the numbers the step computed (`grounded()` in
`src/chat.js`, rounding to the digits written is allowed); a line with an invented number, a refusal, or no answer within the beat
is replaced by the scripted reply. Lines the model wrote carry an "AI" tag in the channel, the MNQ card counts them (and the ones
that failed the check), and the "Agents chat in their own words" switch in Town Controls turns it off.
Test: `node farm/web/town/test/desk.cjs` (stubbed brain: good line used and tagged, invented number refused, switch off, 4-line chat).

The panel and the card show the setup and the backtest evidence next to the ticket. Remember the evidence is modest and
unproven (see `backtest/README.md`), and that the desk never places an order.
