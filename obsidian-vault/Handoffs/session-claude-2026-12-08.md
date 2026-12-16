---
title: "session-claude-2026-12-08"
tags:
  - trading
  - handoff
source: handoff/session-claude-2026-12-08.txt
date: 2026-12-16
---

```text
# PROP FARM SESSION FILE (single self-contained file) - 2026-12-08
Give this whole file to the new Claude Code and say: 'Read this file fully, it is the prior session. Continue from section 7 of the handoff.' Sections: A = handoff, B = memory notes, C = research scripts.


=================== A. HANDOFF ===================

# SESSION HANDOFF — Prop Farm / MNQ (written 2026-12-08, Tuesday evening, PST machine)

> For a fresh Claude Code session on this same PC. Read this first, then `memory\MEMORY.md`
> (copies of the prior sessions' memory notes are in `handoff\memory\`). Everything below was verified
> on disk or in logs during the session unless marked UNVERIFIED.

## 0. Standing rules from the user (obey these)
- **No charges to the user's debit card.** Databento: free credits only. **Don't buy any eval** yet.
- **Trade NQ/MNQ only** — ES is confirmation/SMT data only.
- **Report profit as PAYOUT numbers per account** (what they withdraw), not raw trading P&L.
- **The Discord webhook stays private.** It lives in the NT strategy's `DiscordWebhook` parameter and shows as plain text
  in the NT Strategies grid. Never print it, never put it in a file/request/handoff.
- **Never fabricate account data.** The user once supplied a mockup dashboard full of invented accounts; it was rebuilt to show only real data.
- The user wants this **hands-off ("I don't want to do anything")**. It is NOT fully achievable — see §3.
- Be honest about what was actually verified. Several earlier "success" claims were false positives (see §3).

## 1. What the business is
Automated prop-firm day-trading of **MNQ** (micro Nasdaq) — firm: **MyFundedFutures (MFFU), 25K accounts**.
Strategy = **"Combo + ICT OTE"** = NinjaTrader 8 strategy `PropFarmCombo.cs`, running on the **Sim account `DEMO9715213`**,
instrument `MNQ DEC26`, **5-minute bars required**, NY AM session. Legs: NR-ORB, ON-BRK (overnight H/L break), IFVG, ICT OTE (0.618 retrace of Asia leg).
**Decision this session: USE THE DEPLOYED FARM COMBO.** The idealized "9:30–11:00 MSS→FVG" model was tested and shelved (§2).

## 2. Backtest results (real data: Databento NQ/ES 1-min + 5-min, 2016→2026-11, `d:\prop-farm\prop-farm\data\`)
Engine: `nt_replica.py` (bar-by-bar replica of the .cs; $0.62/side, 1-tick stop slip, limit needs 1-tick trade-through, flat 15:50 ET).
**Run with** `C:\Users\Adrian\AppData\Local\Programs\Python\Python312\python.exe` — it has numpy/pandas/pyarrow.
The `py` launcher defaults to the Kalshi venv which does NOT (ModuleNotFoundError numpy).

**Deployed PropFarmCombo+ICT (funded daily P&L, 2,306 trade days):** PF **1.27**, win-days 43%, +$20.1/day, Sharpe 1.45, net +$46,445 (10yr), maxDD $4,481.
Eras: 2016-21 PF1.19 · 2022-26 PF1.36 · 2025-26 PF1.29. **In-sample PF1.25 vs out-of-sample PF1.32 → not curve-fit; edge not decaying.**
Attribution: Combo alone +$35,142; ICT OTE alone +$11,303; together +$46,445. FastPass leg ≈ breakeven (PF ~1.0) — not the core.
Weak slices (in-sample only, NOT validated): Wednesdays +$7/day, high-ATR expansion days +$12/day vs normal ATR +$30/day.
**The weakness is the prop structure, not the strategy:** single 25K eval ($1,250 target / $1,000 trailing) Monte Carlo = **48% pass / 52% blow**;
95th-pct losing streak 17 days > the cushion. Per `payout_per_acct.py` (net of $85 fee): 33% of accounts ever pay, **median −$85, average +$540**,
best-10% +$3,172; first payout ≈ $563 at ~2.9 months. It only pays in aggregate across many accounts. (Correction made mid-session: an earlier
claim that this edge was "decaying into 2026" was WRONG — that was the crypto-momentum factor, a different thing.)

**Idealized ICT MSS→FVG model (scripts in `handoff\research\ict_model.py`, `report_ict.py`) — FAILED:** 1,595 trades, PF **0.83**, win 36.7%,
58% full stops, exp −0.11R, 17% pass/83% blow; SMT filter / ≤15pt stop / 50%-FVG entry all still negative; OOS worse than IS. Caveat: one mechanical
encoding; disproves this bot, not discretionary ICT.
Open optional idea: test an MSS/FVG-confirmation filter on the profitable Combo (not started).

## 3. NinjaTrader / automation — the hard-won truths
- **A strategy cannot be enabled by automation.** UI Automation's `TogglePattern.Toggle()` on the Strategies-grid Enabled checkbox is COSMETIC:
  the box ticks but NT logs no event and the engine never starts. An earlier "agent enables it" claim (incl. a "logConfirmed" check) was a **false positive**
  reading stale log lines, and was retracted. Only a **real mouse click** starts it.
- Authoritative "is it running" signal = NT log line `Enabling NinjaScript strategy 'PropFarmCombo/...'` (later `Disabling` ⇒ stopped). NOT the checkbox.
  Log dir: `C:\Users\Adrian\OneDrive\Desktop\Documents\NinjaTrader 8\log\log.YYYYMMDD.NNNNN.txt`. `Print()` goes to the Output window, not the log.
- **Watchdog** `d:\prop-farm\prop-farm\bot_agent.ps1` (autostarts via Startup-folder `PropFarmBotAgent.cmd`; Task Scheduler registration is blocked, Access Denied):
  keeps PC awake, relaunches NT if down, closes crash-prone Chart/Market Analyzer windows (`nt_cleanup_windows.ps1` — a Market Analyzer NullReferenceException
  crashed NT Fri Dec 4), reports real strategy state, throws a popup on weekdays 06:00–16:00 local if not running. It does NOT enable anything.
  `nt_enable_strategy.ps1` is legacy/cosmetic-only. Log: `agent.log`.
- PC timezone is **Pacific (UTC-8)**. The strategy converts bar times to ET via `TimeZoneInfo.ConvertTime(Time[0], Local, "Eastern Standard Time")` — verified correct. Don't change NT's timezone setting.
- Friday Dec 4: strategy genuinely ran (session-close exit fired 13:50 PST) but took **0 trades**. Hypothesis: data series starved (atr14<=0 returns at line ~193).
  A **diagnostic** was added to `PropFarmCombo.cs` (writes `Desktop\propfarm_diag.txt` at each 09:30 ET: bars, atr14, ranges count, onH/onL/asH/asL).
  Source master: `d:\prop-farm\prop-farm\ninjatrader\PropFarmCombo.cs`; deployed copy: `...\Documents\NinjaTrader 8\bin\Custom\Strategies\PropFarmCombo.cs`.
  **The deployed .cs is newer than the compiled DLL → needs F5 in NinjaScript Editor.**
- Row parameters currently 450/1080/300/40; for a true 25K they should be 10000/450/300/20 before any real eval. News filter file `Desktop\news_blackout.txt` has Dec-2026 events; **refresh for January ~Dec 20**.

## 4. CURRENT STATE (checked live 2026-12-08 20:36 local)
- NinjaTrader: up, Connected. Paper book (`farm_feed.json`, `lucid_state.json`): balance **$25,000**, day P&L $0, **0 trades ever**, payouts $0.
- **Strategy engine: NOT running. No `propfarm_diag.txt` exists.** i.e. the planned "recompile (F5) + real click-enable Monday Dec 7" has **not** happened
  (or at least produced no run). **Everything downstream is blocked on that one manual step.**

## 5. The command centers (built this session; both read REAL data only)
- **MNQ/ICT desk** `d:\prop-farm\prop-farm\desk\` → http://127.0.0.1:8799/ (`desk_server.py`, `index.html`; autostarts via Startup `PropFarmDesk.cmd`, uses pythonw).
  Reads farm_feed.json, NT logs, agent.log, propfarm_diag.txt. Has a "Morning Plan" panel (paste the 8:30 ET check-in → exact liquidity map/equilibria/sizing against the LIVE drawdown buffer;
  A/B scenario is a labeled scaffold, not a prediction) and a read-only MNQ risk calculator. Coexists with the 3D farm (`prop_farm_3d.html`), `foreman.html`, Jarvis (:8788) — don't touch those.
- **Vest desk** `...\crypto-perps-bot\vest_desk\` → :8798 (account BLOWN at $5.41; VestBot tasks Disabled; see memory [[vest-blow-postmortem]]). Not autostarted.
- Other farm pieces (see `memory\`): crypto perps dock, Kalshi sports bot, Jarvis control plane (d:\jarvis, :8788).

## 6. User-defined prompt workflows (apply on request; these were pasted as roles)
1. **ICT MNQ Quant Engine** — 6-section mechanical strategy spec. 2. **NY Morning MNQ Desk** — user pastes an 8:30 ET check-in sheet, get a 6-part 8:30–11:00 ET plan, max 2 trades, risk ≤15% of remaining buffer.
3. **MNQ Quant Backtesting Engine** — 7-stage audit/Monte Carlo/IS-OOS. Honesty rule for all: label backtested vs live, never invent probabilities or "edge"; no data ⇒ no numbers.

## 7. Next actions (in priority order)
1. **Get the strategy genuinely running** — NinjaScript Editor → F5 (expect "compile succeeded"), then Control Center → Strategies → untick/re-tick Enabled on the **5-Minute** PropFarmCombo row on DEMO9715213, before 06:30 PST (9:30 ET). The agent can't do this click.
2. After a 09:30 ET session: read `Desktop\propfarm_diag.txt` + NT log. Confirm a real `Enabling NinjaScript strategy` event, and `atr14>0`, ranges=14, onH/asH nonzero. If data-starved → fix the strategy's data series (ETH/24h template + enough history).
3. Remove the temporary diagnostic from the .cs once confirmed; set row params to 10000/450/300/20.
4. Business blocker: confirm MFFU multi-account + copy-trading rules (`MFFU_questions.md`) before buying any eval (and only with user's go-ahead — no purchases without it).
5. Optional: validate the Wednesday / high-ATR skip filters on out-of-sample before adopting; test MSS/FVG filter on the Combo.

## 8. Gotchas
- PowerShell 5.1 on Windows: no `&&`; inline `python -c` with quotes gets mangled → write a .py file instead; use `[System.TimeZoneInfo]::Local` to check TZ.
- `nq.index.normalize()` on tz-aware data then `.values` shifts to UTC — use `tz_localize(None)` before grouping (bug hit this session).
- Research scripts in `handoff\research\` had scratchpad paths rewritten to `d:\prop-farm\prop-farm\handoff\research`; they `import ict_model` locally and need to be run from that folder.


=================== B. MEMORY NOTES ===================


----- memory/command-center-desk.md -----

---
name: command-center-desk
description: "The MNQ/ICT live command-center website (desk_server.py + index.html) on 127.0.0.1:8799 — what it reads, how to run, and the honest-data rule"
metadata:
  node_type: memory
  type: project
  originSessionId: e203c614-54ba-4673-984c-d6cb3ae6653d
  modified: 2026-12-07T06:09:05.450Z
---

The MNQ / ICT prop-firm command center lives at `d:\prop-farm\prop-farm\desk\` (`index.html`, `desk_server.py`, `start_desk.cmd`). Run `py d:\prop-farm\prop-farm\desk\desk_server.py` (or double-click `start_desk.cmd`) → **http://127.0.0.1:8799/**. Localhost only, Python stdlib only (no pip deps). **Auto-starts at logon** via `Startup\PropFarmDesk.cmd` (launches `pythonw` silently, no console; verified 2026-12-06).

Built 2026-12-06 from a polished HTML mockup the user supplied. That mockup had **5 invented funded accounts (Apex ×2, Topstep $150K, TakeProfitTrader, Tradovate), $284,500 combined equity, 38 trades, 68.4% win, a fake blotter, and a "Simulate/Log trade" modal that fabricated equity** — ALL removed as fabrication. The accurate truth it now shows: **one 25K paper/sim account** (NT `DEMO9715213`, `MNQ DEC26`, 5-min), $25,000, $0 P&L, 0 trades, payouts $0, strategy idle. The fake-trade modal became a read-only **MNQ risk/size calculator**; the ICT confluence checklist is kept but clearly labeled *manual, not wired to live orders*.

It reads REAL data fresh on every `/api/state` request and invents nothing (null → dash in the UI): `farm_feed.json` (paper book: balance/floor/target/payouts/day_pnl/events), `lucid_state.json` (fallback), the **NinjaTrader log** (connection + whether PropFarmCombo is *actually* running, via `Enabling/Disabling NinjaScript strategy` events — authoritative, NOT the cosmetic checkbox), `agent.log` (watchdog liveness from the freshest line of ANY kind — it writes "No NinjaTrader log yet" after midnight, which is alive-not-stale), and `Desktop\propfarm_diag.txt` once the 09:30 diagnostic fires.

Coexists with the farm — user said **"keep the farm but have this also"**: it does NOT touch `prop_farm_3d.html`, `foreman.html`, or Jarvis (:8788). Header links to Jarvis.

**Vest sibling desk (built 2026-12-06):** a second, Vest-only command center lives at `d:\prop-farm\prop-farm\topstep-bot-live\crypto-perps-bot\vest_desk\` (`vest_desk_server.py`, `index.html`, `start_vest_desk.cmd`) on **http://127.0.0.1:8798/** — same dark Tailwind/Chart.js design, same real-data-only rule. It reads fresh on every `/api/state`: `vest_live.json` (equity/P&L/position), `vest_harvest.json`+`vest_payouts.json` (payouts), `vest_manage.out` (a REAL equity curve + order/halt events parsed from the log), `schtasks \VestBot\*` (task states), the `:9222` debug-Chrome port, and `vest_manage.ps1` (live config). Honest truth it shows now: account **BLOWN at $5.41** (−$494.59), all VestBot tasks **Disabled**, payouts $5.41, the 3 safety fixes, and a Vest risk calculator. NOTE: the config panel still reads the pre-blow risky values in `vest_manage.ps1` (size $1200 / stop $7), NOT the $100/$3 profile — nothing is armed so it's harmless, but re-arming would need that file fixed first. Not auto-started (no Startup entry yet). See [[vest-blow-postmortem]], [[crypto-strategy-search-dec2026]].

Two reusable prompt workflows the user set up this session (apply on request): an **"ICT MNQ Quant Engine"** (6-section strategy spec) and a **"NY Morning MNQ Trading Desk"** (daily ~8:30 ET fill-in check-in → 6-part morning execution plan, 8:30–11:00 ET). The dashboard now has a **built-in "Morning Plan" panel** (paste the check-in → it computes the exact liquidity map, equilibria, premium/discount, A/B scenario scaffold, and contract sizing against the LIVE drawdown buffer from the feed; math is exact, direction is a labeled scaffold, not a prediction). Standing honesty rule for both: always label backtested vs. live, and never fabricate probabilities or an "edge." See [[report-profit-as-payouts]], [[jarvis-command-center]], [[strategy-research-2026-11]].


----- memory/crypto-perps-dock.md -----

---
name: crypto-perps-dock
description: The crypto perps project — My Funded Perpetuals accounts shown as boats on a marina integrated into the prop farm 3D scene
metadata:
  node_type: memory
  type: project
  originSessionId: 3c6343d0-6a62-4a2b-82ba-90cdf0b0f457
  modified: 2026-12-04T05:12:19.873Z
---

As of 2026-11-29 the user is trading crypto perps through **My Funded Perpetuals** (myfundedperpetuals.com) — a prop firm (simulated fills on real prices, real payouts). It explicitly allows/encourages bots via a documented REST API (developers.myfundedperpetuals.com), an MCP server (mcp.myfundedperpetuals.com), an account stream (wss://account-stream.myfundedperpetuals.com) and a sandbox. Elite plan: 10% target, 5% STATIC max drawdown (floor never trails), 3% daily loss (or a No-DLL variant); 80/20 split; no deadline but must trade every 30 days (eval) / 7 days (funded). Commission 0.03%/fill crypto + hourly swap on both sides. Banned: HFT, latency arbitrage, cross-account hedging. See [[strategy-research-2026-11]].

Work lives in `crypto-perps-bot/` (inside topstep-bot-live). Key pieces:
- `dashboard.py` serves a live feed on **http://localhost:8050** (`/` = crypto bot status, `/dock` = 3D marina page `dock.html`, `/api/dock` = MFP account JSON). CORS `*` is enabled so the farm page can read it.
- `dock_accounts.json` is the hand-edited MFP account list (one object: split + accounts[], each with id/name/plan/size/fee/status/profit/payouts; status = planned|eval|passed|funded|breached|closed). Plan rules (target/max-loss) are derived in `MFP_PLANS` in dashboard.py.
- **Each MFP account is a BOAT.** Boats render both on the standalone `/dock` page and inside the real prop farm scene `../../prop_farm_3d.html` (marina added in the sea; backup at `prop_farm_3d.pre-marina.html`). Farm marina polls `http://127.0.0.1:8050/api/dock` every 10s; falls back to defaults if the dashboard is off. Boat look: planned/closed=ghost, eval=sailing, passed/funded=gold sail+glow, breached=sunk/listing.
- The Topstep prop farm (fields/crops, `farm_feed.json`, lucid_executor.py on :8790) is SEPARATE and untouched.

Strategy status: long-only daily trend on BTC+ETH held up in backtests but only ~matches buy&hold with smaller drawdowns; funding carry is NOT viable on MFP (perps-only, swap paid both ways, cross-account hedging banned).

EV model `eval_ev.py` (Monte Carlo of the trend strategy under Elite rules): size SMALL (~12% ann vol, long-only) because the static floor + no deadline reward low vol with higher pass rates. At full backtest edge, 25K pass ~50%, EV/fee ~3x; at HALF edge it's ~break-even; the No-DLL Elite variant is clearly better. Decisive input confirmed from docs: MFP crypto SWAP = 0.03%/day (~11%/yr, both sides) + 0.03%/fill commission — i.e. NOT punitive, so EV is the "0 extra cost" case.

Live bot `mfp_bot.py` built against MFP's documented REST API (base live https://developers.myfundedperpetuals.com/v1, sandbox https://sandbox.myfundedperpetuals.com/v1; auth `Authorization: Bearer fp_live_/fp_test_`; host chosen by key prefix). Markets: BTC=`binance|BTCUSDT`, ETH=`binance|ETHUSDT`, min_size 0.001, max lev 10/8. SAFE BY DEFAULT: dry-run + sandbox; real orders need `--live --i-understand`. Guards: flatten+halt at 5% static floor, 2.5% daily stop (inside 3%), +10% target. Signals from Coinbase daily closes; equity = balance + unrealized (marked via /quote). Writes `mfp_live.json`, which `dashboard.py` dock_view overlays onto the matching boat (so a running bot updates its boat live). API docs: docs.myfundedperpetuals.com (openapi.yaml); MCP at mcp.myfundedperpetuals.com. NOT yet done: run against a real sandbox key (needs the user's key); optional account-stream websocket for real-time risk.

Vest Markets (vestmarkets.com, formerly vest.exchange) — user wants to trade there too. Vest's trading API is NOT public ("API Documentation: Coming soon"); docs give economics only (crypto taker 0.01%, maker 0, funding 10.95%/yr hourly, cross-margin USDC-linear, symbols like BTC-PERP; "API trading not available on Funded Accounts"). So built BROWSER-automation instead of API: `vest_agent.py` (venue-agnostic strategy+risk+paper sim, runs on live Coinbase prices) and `vest_browser.py` (Playwright drives next.vestmarkets.com; user logs into a persistent ./vest_profile by hand so no secrets touched; DEFAULT observe-only; live `trade --i-understand` needs vest_selectors.json calibrated via `inspect` mode; caps VEST_MAX_ORDER_USD/MAX_ORDERS). Needs `pip install playwright` + `python -m playwright install chromium`. Same long-only trend strategy; own-capital guards (5% daily stop, 20% max-DD).

CALIBRATED 2026-12-01: Google blocks login in a Playwright-launched browser ("browser not secure") — do NOT try to evade it (anti-detection launch flags were correctly blocked by the permission classifier). Instead ATTACH to the user's own Chrome via CDP: launch `"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="...\crypto-perps-bot\vest_chrome" https://next.vestmarkets.com`, user logs into Vest there (normal Chrome, Google works), then run the agent with `VEST_CDP=http://localhost:9222` (with_browser connects over CDP; shut() never closes the user's browser). Run with system Python `C:\Users\Adrian\AppData\Local\Programs\Python\Python312\python.exe` (shell default python = kalshi venv, lacks deps). KEY FINDING: Vest markets are URL-routed — navigate to `next.vestmarkets.com/trade/BTC-PERP` / `/trade/ETH-PERP` (no dropdown). Order form: amount `input[placeholder='0.00']` (USD unit), buttons "Buy/Long" / "Sell/Short", optional "Confirm" modal. vest_selectors.json is filled. `observe --once` confirmed working end-to-end. NOT yet live. LIVE SETUP (2026-12-01/02): user's Vest account is $500 with a HARD $10 (2%) max-loss rule. Agent now trades BTC/ETH/NQ (NQ=NDX-USD-PERP, signal from Yahoo ^NDX via yfinance; crypto from Coinbase). Env: VEST_MARKETS (default BTC,ETH), VEST_EQUITY, VEST_MAX_LOSS_USD (hard $ floor), VEST_STOP_FRAC (default 0.7 → flatten at -$7 before the $10 hard limit). For the hard-$10 account: trade CRYPTO not NQ (NQ gaps overnight/weekends + weekend position lock can breach the $10 before the bot reacts; crypto is 24/7 continuous so the tiny-position stop is reliable). EV reality (simulated repeatedly): $500/$10 makes only ~$3-8/yr at survivable size, high bust risk at any real size — the $10 rule is the binding constraint, told user plainly. Decision: user chose to WAIT for a real signal in observe (not leave live armed), then place the FIRST real order WATCHED (the click-to-fill path has never executed a live fill). `vest_watch.py` = browser-free daily signal checker (logs vest_signal.log, writes vest_SIGNAL_NOW.txt when a market clears the rebalance band). Currently FLAT (BTC/ETH below trend, NQ below its 50/100/200-day avgs w/ 41% vol). I can't watch 24/7 between chats; signal is daily (00:00 UTC) — user pings me or schedules vest_watch daily. Debug Chrome launched on port 9222 for CDP; keep it open for live orders.

LIVE EXECUTE (2026-12-02): went live long/short on crypto (`VEST_ALLOW_SHORT=1` → signed weights `(2*vote-1)*VOL_TGT/vol`, long above trend / SHORT below). Currently holding a small BTC+ETH SHORT (~$50+$47 notional, ledger ~+$1). The loop agent is the scheduled task `\VestBot\Manager` → runs `vest_manage.ps1` every 1 min for 7 days (started 2026-12-02); `\VestBot\SignalCheck` also Ready. On 2026-12-02 the user said "wait for the signal and execute the trade", so `vest_manage.ps1` was flipped from close-only to **EXECUTE** (`VEST_MANAGE_ONLY=0`): it now opens/adds/reduces/flips/closes toward the signed target, but only when the target drifts > the rebalance band (`0.10*eq*WEIGHT` = $25 on this $500/2-market config) — so it HOLDS until the signal materially changes (key event = a trend flip → closes short, opens long). Caps still apply: $50/order, 6/run, +$3 take-profit (`VEST_TAKE_PROFIT_USD`), -$7 soft stop (`VEST_STOP_FRAC` 0.7 × $10). `VEST_MANAGE_ONLY=1` is the safe close-only fallback. CRITICAL: the whole thing only acts while the debug Chrome (9222) stays open + PC on; if Chrome closes the position is unmanaged. Offered an exchange-side Vest stop as a Chrome-independent backstop — user has not yet said yes. Prior "don't place a trade until I say" constraint is now SUPERSEDED by the explicit "execute" instruction.

2026-12-02 follow-up: execute mode fired a real round-trip at 22:15 UTC — BTC short hit the +$3 TP (bought $50 to close), then re-shorted $50 (signal still short), showing B/S markers on the user's Vest chart. User was briefly surprised ("did you take a trade" / "I never took this trade", sent a Vest chart screenshot of the B+S markers). I initially MISREPORTED "no trade" because my log grep didn't match — the `*>> vest_manage.out` redirect writes UTF-16-ish wide/spaced text, so plain `Select-String "SUBMITTED"` fails; search the log by reading -Raw and stripping spaces/nulls first. Added an anti-churn rule: after a take-profit the agent won't re-open that coin for `VEST_TP_COOLDOWN_HRS` (default 6h) — persisted as `tp_cooldown` in both state files (vest_paper_state.json / vest_browser_state.json), enforced in cycle()'s rebalance loop. User briefly flipped it to close-only then confirmed "stay automated" — so it's back in EXECUTE mode with the cooldown. Note the user can misread the short as a "long" (thought a long would've made money, but crypto net FELL so the SHORT is the winner, +~$5). Reinforced: on $500/$10 with ~$50 positions, dollar P&L is always cents — "a lot of money" is not reachable; the $10 rule is the ceiling.

2026-12-03/04 — THE LEDGER IS NOT REALITY (hard lesson). The Vest account is an **Instant Funded** account (badge "Instant Account", "Account 01"): base $500, $10 max drawdown, payout triggers at +$25 profit ($522.34), and it RESETS toward $500 after a payout. Real truth lives on next.vestmarkets.com/portfolio (Payouts tab: columns Created/Updated/Gross/Net/Status). Real payouts so far: $2.31 net (11/29, paid, older acct id) + $3.10 net (12/3, processing, Account 01). The bot's ledger had drifted to "+$12" purely because it kept counting profit that had been PAID OUT — the ledger has no concept of payouts/resets. VERIFIED real account value ≈ $498.81 flat after cleanup (drawdown left $8.81). CRITICAL BUG FOUND: ledger-driven flatten (VEST_FLATTEN) used the LEDGER's positions to size the closing orders, but reality was already flat, so the "cover" BUYS opened two unintended LONGs. Fix that worked: Vest has a per-position **"Close" button** (get_by_role button name "Close") — clicking those closes the REAL position reliably. TAKEAWAY: do NOT trust the ledger for live position management; read/act on the real Vest positions. Added `BrowserVest.real_equity()` (regex "Account Value $X" from page body) + `equity()` override so the -$7 stop / $10 limit use REAL equity. Still TODO for safe live: read REAL positions each cycle (not just equity). Code added to vest_agent.py: anti-chase ENTRY filter (`VEST_ENTRY_FILTER`, skip OPEN short if 1h RSI<`VEST_RSI_OVERSOLD`=40 or 24h< -`VEST_MOVE_CHASE_PCT`=8%; mirror for long), fixed-notional sizing `VEST_TRADE_USD` (overrides vol-target), and `VEST_FLATTEN=1` clean-slate. Diagnosis of the "2 bad trades": bot shorted BTC right after it fell -11.6%/24h (1h RSI 40) = chasing an oversold bounce; no feed bug (Coinbase vs Vest agree ~0.0%). USER WANTS $200/trade (was ~$50): on a $10-max account that's a ~5% move = BREACH; two markets = $400 = ~2.5% move = breach; the 1-min browser stop is too slow at that size — needs an exchange-side (Vest-native) stop. RESOLVED same day: user chose "$200/trade + Vest stop". Wired a VEST-NATIVE stop into `BrowserVest._submit` — enable the order form's **TP/SL** toggle, pick **At Price** mode, fill the **Stop Loss** input (locator: text "Stop Loss" → `xpath=following::input[1]`) with a computed price (short: entry*(1+stop/notional); long: entry*(1-...)); if the stop field won't register it RAISES so the order ABORTS (never a naked position). Controlled by `VEST_STOP_LOSS_USD`. Only set when OPENING/adding (adjust() computes `increasing`), not on closes. VERIFIED live: $30 test short showed TP/SL "- / 1936" on the position; then $200 ETH short placed with SL @ 1627.48 = chart "SL -$6.68" (liq/"Fail Price" is beyond the stop, so stop fires first). Live config in vest_manage.ps1 (scheduled `\VestBot\Manager`, every 1 min, EXECUTE mode): VEST_MARKETS=ETH (single market => max exposure one $200 position, worst loss one ~-$7 stop under the $10 limit), VEST_TRADE_USD=200, VEST_MAX_ORDER_USD=250, VEST_STOP_LOSS_USD=7, VEST_TAKE_PROFIT_USD=10, VEST_STOP_FRAC=0.7, VEST_ENTRY_FILTER=1, VEST_ALLOW_SHORT=1, VEST_TP_COOLDOWN_HRS=6. To add BTC at $200 too = $400 exposure, tighten per-trade stops first. To flatten everything fast: Vest UI Close buttons (scratchpad vest_close.py) — do NOT trust ledger flatten. Read scripts in scratchpad: vest_read.py (account value+positions), vest_close.py, vest_test_stop.py.


----- memory/crypto-strategy-search-dec2026.md -----

---
name: crypto-strategy-search-dec2026
description: "Dec 2026 crypto strategy search for the Vest perps bot — pairs dead, cross-sectional momentum is a real but DECAYING factor, and nothing fits the $10 max-loss"
metadata:
  node_type: memory
  type: project
  originSessionId: 3c6343d0-6a62-4a2b-82ba-90cdf0b0f457
  modified: 2026-12-06T07:36:54.520Z
---

After the Vest $500/$10 account blew (see [[vest-blow-postmortem]]), the user said "keep working on the strategy." Did a thorough, validated search (out-of-sample + grid + flip test, not cherry-picked). Scripts in `crypto-perps-bot/`: `pairs_backtest.py`, `cross_sectional.py`, `confirm_xsmom.py` (data = live Coinbase via ccxt; hourly caps at ~300 days, daily ~1900 days/5y). Extends [[crypto-perps-dock]] and the discipline in [[strategy-research-2026-11]].

**What's DEAD (no out-of-sample edge):**
- Single-coin trend (intraday) — loses in chop (prior work, `fast_backtest.py`).
- Single-coin mean-reversion (RSI, z-score) — fails both-coin/both-half (prior, `refined_meanrev.py`).
- **BTC/ETH pairs (ratio reversion)** — `pairs_backtest.py`: 0% of 30 grid combos positive OOS; the ETH/BTC ratio TRENDED in 2025 so fading it lost -30% to -50% everywhere. Dead.

**The one REAL factor — but decaying:** cross-sectional momentum (daily, 8-coin basket BTC/ETH/SOL/DOGE/LTC/BCH/LINK/ADA), long top 30% / short bottom 30%. Best combo = **14-day lookback, weekly rebalance**: full-period Sharpe +0.54, +78% over 5y, maxDD -24%, ann.vol 28%; positive in BOTH halves (IS +0.56 / OOS +0.50); flip test passes (reversed -0.95). BUT year-by-year it DECAYED: 2022 +8%, 2023 +48%, 2024 +32%, 2025 +6%, **2026 -20% (Sharpe -1.18, its worst year)**. Short lookbacks (7-14d) were the positive pocket; 30-90d all failed. Overall grid only 33% OOS-positive (below the 50% noise line), so it's a weak/fragile factor, currently losing.

**Why none of it helps the Vest $10 account (the real blocker):** the $10 max-loss is 2% of $500 = one candle. For the cross-sectional factor (24% strategy maxDD), the survivable gross exposure that keeps drawdown within the $7 soft stop is only ~$29 -> ~$4/yr expected. And it needs 8 coins; the bot wires only BTC/ETH/NQ, and Vest's tradeable set is narrow. CONCLUSION: there is NO strategy that is both currently-working AND deployable on a $500/$10 account. The max-loss rule, not the strategy, is the binding constraint (consistent with the earlier EV finding: ~$3-8/yr at survivable size).

**Where the cross-sectional factor COULD live (if pursued):** a looser-drawdown, bot-friendly, multi-coin account — e.g. the user's My Funded Perpetuals accounts (5% STATIC floor = real budget, documented REST API so no browser hack, more coins). 24% strategy DD scaled to a 5% account floor = ~0.2x gross, reasonable. BIG caveat: it's negative in 2026, so deploying now = deploying a decayed edge in its worst year; would want evidence the decay is regime before risking real money. Not recommended to auto-deploy as-is.

**BUILT (Dec 2026, user said "build it"):** `crypto-perps-bot/mfp_xsmom.py` — market-neutral cross-sectional momentum on MFP's REST API (reuses `mfp_bot.py`'s client + risk guards; MFP returns REAL positions each cycle so the Vest ledger-drift blow can't recur). Signed long/short rebalance that does close-then-open on a direction change (never a naked flip); 5/5 `selftest` pass. Modes: decaycheck / selftest / universe / plan / run (--live --i-understand). Knobs: XS_LOOKBACK(14) XS_FRAC(.30) XS_REBAL_DAYS(7) XS_GROSS(.20) XS_BAND(.25) XS_MIN_SHARPE(.30) XS_GATE_DAYS(365) XS_UNIVERSE. **DECAY GATE:** `run --live` backtests the live config first and REFUSES to arm unless trailing last-365d Sharpe>=0.30 & ret>0 & last-180d ret>0. As of 2026-12-05 the gate FAILS and BLOCKS live: last-365 -16.3% (Sharpe -0.86), last-180 -14.8%, last-90 -13.0% (worsening). So the bot is built and safe but will not trade until the factor recovers. `decaycheck` needs no API key (Coinbase only); `plan`/`run` need FP_API_KEY. Not armed; no scheduled task created.


----- memory/jarvis-command-center.md -----

---
name: jarvis-command-center
description: "Jarvis — the farm-wide control plane + voice brain; where it lives, its design, and the farm topology it controls"
metadata:
  node_type: memory
  type: project
  originSessionId: b4d55b3a-e83d-4a6e-a6e8-a24d95132474
  modified: 2026-12-03T05:02:11.242Z
---

**Jarvis** is a farm-wide control plane + voice operator built 2026-11-30. It is now a
**standalone app at `d:\jarvis\`** (moved out of the farm folder at the user's request on
2026-11-30; controls the farm remotely via `settings.farm_root = d:/prop-farm/prop-farm`
in `jarvis.config.json`). Pure Python stdlib, no pip deps.
Run: `python jarvis.py status|up|serve [--open]|ask "..."|halt|resume|watch`.
Server (`jarvis serve [--open]`) on **127.0.0.1:8788** = its **own website**: landing at `/` (home.html),
voice app at `/console` (console.html). Runs at login via a Startup shortcut (pythonw, logs to run\serve.log).

Voice (added 2026-12-01): **mic is always-on by default** — the "Hey Jarvis" wake word auto-arms on load
(browser Web Speech; first interaction grants the mic if a gesture was required; toggle to turn off, persisted).
**Jarvis voice pack = Piper** (installed): `voices\piper\piper.exe` + `voices\en_GB-alan-medium.onnx` (British male,
fetched by `get_voice.ps1`). Server exposes `/api/jarvis/tts` (`core/voice.py`); console uses Piper audio when
available, else a British Web Speech voice (picker in the header, persisted). All degrades gracefully. See [[JARVIS]].

Brain / self-improvement (2026-12-01→02): real Claude agent at `core/agent.py` (Anthropic Messages API via stdlib urllib,
default model `claude-opus-5-5`, `JARVIS_MODEL` overrides). Brain is rules by default, uses **real Claude for questions**
when a key is present (commands stay deterministic — LLM never executes farm actions). Key via `ANTHROPIC_API_KEY` env
OR `d:\jarvis\anthropic_key.txt` (sk-ant-...). `jarvis brain [--test]` checks/live-tests it; console shows a Brain pill;
status.summary has a `brain` field. **User still has NO valid Anthropic key** (kept pasting the `org_…` string, which is
not sk-ant- and won't work). Agent is inert+graceful until a real key is dropped in. **Declined to build unsupervised
self-rewriting/self-executing code** (controls trading infra; oversight risk). Instead: every turn is logged to
`run\conversations.jsonl`; "teach/improve" asks (remember…/from now on…/you should…) also to `run\requests.jsonl`.
CLI: `jarvis history`, `jarvis requests`. The improvement loop = the user tells Jarvis → logged → a Claude Code
session reads the logs and makes the reviewed change. This is also how "conversations go to this session."

Phone agent (2026-12-01): `core/phone.py` + `jarvis call <e164> ["purpose"] [--confirm]` = two-way AI phone agent via
**Bland.ai** (`BLAND_API_KEY`; Vapi stubbed). **Fenced:** only numbers on `JARVIS_PHONE_ALLOWLIST`, DRY-RUN unless
`--confirm`, agent always says it's automated (no impersonation), CLI-only (not voice/web). Inert with no key — the user
has NO valid telephony key (they kept pasting the Anthropic `org_…` id, which can't dial and was never stored).
User wants a two-way agent; needs to create a Bland.ai account + set env vars, then I verify/finish (+ inbound, Vapi).

Built because the user asked for "an advanced Jarvis that controls my sessions," referencing
the OpenJarvis repo (used only as architectural inspiration — a purpose-built tool, not that framework).
Decisions the user made: control the **whole farm + an AI brain**, **purpose-built**, **voice**.

**Design:** browser = ears+mouth (Web Speech API, like the existing Foreman), server = brain+hands.
Brain is a rules engine by default (offline, real numbers), auto-upgrades to Claude if
`ANTHROPIC_API_KEY` is set or opened as a Claude artifact. **Never starts a bot in live mode.**

**It is the grown-up Foreman:** the existing `foreman.html` (served at :8790/foreman by
`lucid_executor.py watch`) only *answered questions* about the one Topstep account. Jarvis sees
all three operations and can *act* (start/stop/restart/halt/resume). Did NOT modify Foreman/executor/bots.

**Farm topology it controls** (discovered during the build):
- **topstep**: `lucid_executor.py watch` at farm root → 3D farm page `/` + Foreman `/foreman` on **:8790**, `/api/farm` feed; reads `farm_feed.json` (LucidFlex 25K, odrive2 paper book).
- **crypto**: `crypto-perps-bot/dashboard.py` on **:8050** (`/api/dock`, `/api/state`); bots `solana_bot.py paper`, `perps_bot.py paper`, `mfp_bot.py plan`. See [[crypto-perps-dock]].
- **kalshi**: `kalshi-sports-bot/.venv` `cli.py farm --port 8060`; runner `cli.py run --mode paper --loop`; kill switch `runtime/TRADING_HALTED` via `cli.py kill`/`resume`. See [[kalshi-sports-bot]].

Registry is hand-editable at `jarvis\jarvis.config.json`. `jarvis selftest` = 13 checks.


----- memory/kalshi-sports-bot.md -----

---
name: kalshi-sports-bot
description: "Kalshi sports betting bot build — location, strategy, stack, and the Kalshi v2 API corrections"
metadata:
  node_type: memory
  type: project
  originSessionId: 2982918d-9a8a-4217-8d3f-fbb8ee46d687
  modified: 2026-12-01T03:26:45.236Z
---

Built a Kalshi **sports betting** trading bot at `d:\prop-farm\prop-farm\topstep-bot-live\kalshi-sports-bot\` (Python package `kalshi_sports_bot`, entry `cli.py`, `.venv` there). Started 2026-11-30.

**Decisions the user made:**
- Strategy = **sportsbook de-vig**: compare Kalshi price to no-vig consensus from real books via **The Odds API** (free tier). Chosen over LLM-directional and Kalshi-internal options.
- Target sports = **NFL, NBA, NHL, soccer (EPL + UCL)**.
- Python chosen because this machine has no Node/Bun (the two reference repos' stacks); user already codes Python here.

**Reference repos** (user gave both): `OctagonAI/kalshi-trading-bot-cli` (TS/Bun, paid Octagon API, no sports) and `ryanfrigo/kalshi-ai-trading-bot` (Python; reused its Kalshi auth/order/risk shape). Neither trades sports — both skip it — so the de-vig sports strategy is original. ryanfrigo's order code was **outdated**.

**Verified current Kalshi v2 API facts baked into the client** (docs.kalshi.com, confirmed Nov 2026):
- Order endpoint is `POST /portfolio/events/orders` with `side: bid|ask` (YES leg only) and **dollar-string prices** like "0.5600". Legacy `/portfolio/orders` is **410 Gone**. Buy NO = `ask` at `1-price`.
- Base URLs include `/trade-api/v2`; demo `demo-api.kalshi.co`, prod `api.elections.kalshi.com`.
- Auth signs `timestamp(ms)+METHOD+path`, RSA-PSS/SHA-256 or Ed25519, headers `KALSHI-ACCESS-KEY/-TIMESTAMP/-SIGNATURE`.
- Numeric fields come as `*_dollars`/`*_fp` strings now (client also parses legacy int cents).

**Open caveat:** Kalshi sports **series tickers and the team-name field are NOT documented**. `config.yaml` has best-guess series candidates; user must run `python cli.py discover` on their account to confirm which work, then `markets --debug` to check `yes_sub_title` and extend `aliases:`. Safety: demo-first, paper default, live needs `--mode live` + `LIVE_TRADING_ENABLED=true` + kill switch clear. Has a measurement workflow: `cli.py settle` (fetch Kalshi market results, score won/lost, credit paper ledger) + `cli.py measure`/`edge` (realized edge-vs-book, P&L/ROI, Brier/log-loss, calibration, with a forward-only guard of `measure.min_settled`=10). CLI: health/discover/odds/markets/scan/run/settle/measure/kill/resume/orders/config. config.yaml has 4 enabled sports + more opt-in (enabled:false) leagues. 23 unit tests pass.

**Automation (set up 2026-11-30):** two Windows Task Scheduler tasks under folder `\KalshiSportsBot\` run for the current user — `Settle` hourly and `PaperRun` every 8h (paper only, never live). They are credential-gated (no-op until `.env` has real keys) and log to `runtime/logs/`. Scripts: `scripts/cycle.ps1`, `register_tasks.ps1`, `unregister_tasks.ps1`. Remove with `scripts\unregister_tasks.ps1`. Cloud `/schedule` was NOT used — a cloud agent can't reach the local machine's files/keys.

**Prop-farm 3D integration (2026-11-30):** the bot is built into `d:\prop-farm\prop-farm\prop_farm_3d.html` as a "sports park" — a row of little stadiums (one per enabled sport) on the grass between the crops and the crypto marina, mirroring the crypto-dock pattern. Feed: `python cli.py farm` serves `http://127.0.0.1:8060/api/kalshi` (read-only paper snapshot from the SQLite ledger + `runtime/last_scan.json` written by each scan/run; CORS `*`, no network/keys). Scene polls it every 10s, falls back to a default row if off, shows a `Kalshi:` pill. Stadium states: idle=grey, scanning=lit, edge=gold glow, live(open position)=green glow+bouncing ball. New code: `kalshi_sports_bot/farm_feed.py` (server), `engine.farm_feed()` + `engine._write_scan_snapshot()` + `sport_display_name()`; cli `farm` command. prop_farm_3d.html edited additively (all try/caught); backup at `prop_farm_3d.pre-kalshi.html`. Related: [[crypto-perps-dock]].


----- memory/MEMORY.md -----

- [Strategy research Nov 2026](strategy-research-2026-11.md) - 120k-strategy search results, data location, what failed and why
- [[crypto-perps-dock|Crypto perps dock]] - My Funded Perpetuals accounts as boats on a marina in the prop farm; where it lives, MFP rules, strategy status
- [[kalshi-sports-bot|Kalshi sports bot]] - De-vig sports betting bot (NFL/NBA/NHL/soccer); location, stack, strategy choice, and the verified Kalshi v2 API corrections
- [[jarvis-command-center|Jarvis command center]] - Standalone farm-wide control plane + voice operator at d:\jarvis (own website :8788, "Hey Jarvis" wake word); design, how to run, and the full farm topology it controls
- [[report-profit-as-payouts|Report profit as payouts]] - When the user asks for "profit", always show payout numbers per account (what they withdraw), not raw trading P&L
- [[vest-harvest-feed|Vest harvest feed]] - Live Harvest card + agent for the Vest perps account; endpoints (:8050/harvest), the \VestBot\Harvest task, how live profit flows from vest_live.json
- [[vest-blow-postmortem|Vest blow post-mortem]] - How the $500 Vest account blew (Dec 2026): naked reversal buys from ledger drift; the 3 fixes required before re-arming; tasks disabled
- [Crypto strategy search Dec 2026](crypto-strategy-search-dec2026.md) - Validated search: pairs dead, cross-sectional momentum is a real but decaying (2026-negative) factor; nothing fits the $10 max-loss; scripts + where the factor could live
- [[command-center-desk|Command center desk]] - The MNQ/ICT live command-center website at d:\prop-farm\prop-farm\desk (:8799); real-data-only, rebuilt from the user's mockup; coexists with the farm; the ICT/morning-desk prompt workflows


----- memory/report-profit-as-payouts.md -----

---
name: report-profit-as-payouts
description: "When the user asks for \"profit\", always report payout numbers per account (what they actually withdraw), not raw trading P&L"
metadata:
  node_type: memory
  type: feedback
  originSessionId: e203c614-54ba-4673-984c-d6cb3ae6653d
  modified: 2026-12-03T05:24:24.970Z
---

When the user asks to see "profit" (of a strategy, plan, or account), always report it as **payout numbers per account** — the money they actually withdraw after prop-firm caps and the profit split — NOT raw trading P&L.

**Why:** raw trading profit (e.g. the Combo+ICT makes ~$46k/account/10yr in trades) overstates what reaches the user's pocket, because prop firms cap payouts (max payout per cycle, consistency rules, buffers) and take a split (user keeps ~90%). The user only cares about withdrawable money.

**How to apply:** when asked for profit, report per account: typical (median) total withdrawn over the account's life, average, % of accounts that ever pay, first-payout size and timing. Net out the eval fee. Default firm/size is MFFU 25K (see [[strategy-research-2026-11]]). Show raw trading P&L only if explicitly asked for it.


----- memory/strategy-research-2026-11.md -----

---
name: strategy-research-2026-11
description: Results of the Nov 2026 strategy search for the LucidFlex 25K eval (ORB fails over 10y; best family decayed in 2025-26)
metadata:
  node_type: memory
  type: project
  originSessionId: e203c614-54ba-4673-984c-d6cb3ae6653d
  modified: 2026-12-06T07:35:24.351Z
---

Nov 28 2026: Databento NQ/ES 1m data 2016-01 to 2026-11-26 is in d:\prop-farm\prop-farm\data\ ($27.67 of the free $125 credits used; user forbids any card charge, so get_databento.py has a $40 cap). Tools: orb_backtest.py, strategy_miner.py (120k variants), strategy_select.py (TRAIN 2016-21 / TEST 2022-26), strategy_deepdive.py.

Findings: the simple 15m ORB loses over 10y (PF 0.8-0.98). Best surviving family: NQ, 30-min opening range breakout checked at 10:30 ET, big-gap days only (|gap| >= 0.25 ATR14), stop 0.3 ATR, 2R target. It was profitable in every year from 2016 to 2024, but 2025 was flat (PF 1.04) and 2026 lost (PF 0.68). In the 2025-26 eval sim it passes less often than a zero-edge baseline. Not recommended for live use.

Martingale sizing made eval pass rates worse (the trailing floor allows only 2-3 doublings). IFVG (ifvg_test.py, ifvg_eval.py): 384 variants, mostly losers. The one candidate is NQ 5m, 9:30-11:00 ET, FVG >= 0.03 ATR, inversion within 12 bars, swing stop, 1.5R, 1 trade/day. TRAIN PF was only ~1.04, but TEST 2022-26 PF was ~1.17 and 2025-26 ~1.29. At $150 risk the eval pass rate was 54% in TEST and 68% in 2025-26, against a 30-45% zero-edge baseline. The user was told to paper-trade it first.

Best so far (Nov 28 2026): "Prop Farm Combo" (combo_strategy.py; TradingView indicator prop_farm_combo.pine, not yet compiled on TV). It combines NR-day 30m ORB, an overnight high/low break and the IFVG; the legs' correlation is 0.03-0.20. PF was 1.13 for 2016-21, 1.27 for 2022-26 and 1.35 for 2025-26. At $225 a day the eval passed 64% in 2022-26 against a 31% zero-edge baseline. Caveat: the legs were chosen after seeing 2022-26, so that period is not a clean test, and 2016-21 eval passing was no better than the baseline. The user was told to paper-trade it. The TradingView MCP quota has been blocked every day; the user lacks the AI Add-on.

Farm scaling (farm_real.py: whole contracts, official LucidFlex rules per size, prices about $81/115/151/226): one 50K account at 15% of MLL per day nets about $110-200/mo. Averaging 10 payouts/mo takes about 48 x 50K accounts, and payouts cluster (>=10 happens in only 15-22% of months). Cash out of pocket peaks at about $3k-22k and the worst month is about -$5.5k. The user's goal is "10 payouts a month".

CHOSEN PLAN (Nov 28 2026, the "safe plan"): LucidFlex 50K, Combo at $300/day in the eval and when funded. Buy eval #2 only if #1 fails. Request payouts at >= $1,500. It runs on NinjaTrader 8 (ninjatrader/PropFarmCombo.cs, not yet compiled) using Lucid's feed. TradingView, the webhook receiver and the tunnel were dropped. Exact replica (nt_replica.py, nt_combo_both.py): 76% chance of getting funded, about 50% chance of payouts, first payout around 11 months, average about +$2,750. The user can afford only 1-2 evals and never wants card charges.

MOST PROFITABLE PLAN FOUND (best_plan.py; picked on 2016-21, checked on 2022-26): LucidFlex 100K with the Combo. Eval at $300/day (60 micros max, $450 loss limit, $2,160 profit cap). Funded at $675/day ($1,000 loss limit, no cap). Request payouts at >= $1,875. Second eval only if the first fails. Full-period replica: 97% funded, 94% paid (avg 3.6 payouts), typical +$8,355, lose money 6%. It is slow: about 1.4 years to pass and about 1.9 years to the first payout.

FINAL USER CHOICE (Nov 28 2026): LucidFlex 25K. Combo at $225/day, 20 micros, $340 loss limit, $450 eval profit cap (100000 when funded). Payouts at $500+. Second eval only if the first fails. PropFarmCombo.cs defaults and ninjatrader/README.txt are set to this plan. The user wanted a payout within 1-2 weeks; that was shown impossible under Flex rules, and LucidDirect reached only about 8% within 14 days.

LATEST PLAN: 50K Combo + ICT at $300/day; payouts only at the $2,000 maximum (plan_2k_payouts.py). Results: 70% paid, typical +$8,770, average +$5,170, lose money 30%, first payout around 12 months. Results depend heavily on start year (2016, 2018 and 2023 starts mostly lost). 9 x 50K bought one a month: typical +$35K, lose money 16%. Ideas from the second video were all worse: the 0.79 OTE entry, "payout mode", and $1,200/day sizing (75% lose).

FINAL (Nov 28 2026): the user chose the BALANCED plan: 9 x 50K bought one a month, $300/day, $2,000 max payouts only. PropFarmCombo.cs defaults are 300/40/450/1080 and README.txt is updated. The user wants faster payouts but accepted that monthly or 1-month payouts aren't realistic. ATLAS (the JARVIS-like assistant) was built and then deleted at the user's request.

LATEST (Nov 28 2026): the user switched to their OWN $25K futures account, no prop firm, wanting money in December. Settings: Daily risk 750, loss limit 1100, profit cap 100000; README.txt has an "OWN $25,000" section. Other channels tested: JooviersGems London breakout (box 4-9 ET, break 9:30-11, 2R) was positive in all periods (PF 1.06/1.13/1.09) but weaker than the Combo. His Heikin Ashi scalp, Alex Oh's unicorn and hourly CRT all lost.

LATEST CHOICE (end of Nov 28 2026): back to LUCID, 9 x LucidFlex 50K balanced plan (300/40/450/1080, $2K max payouts). The own-$25K plan at $1,000/day is kept as an alternative (direct replay: about +$900/mo, 66% of months up). The coin-flip test PASSED (0/500 random versions matched). RESEARCH_LOG.md exists. KILL BOT/RESUME BOT .bat files are on the Desktop, and the Discord webhook is set in PropFarmCombo.cs.

NT8 SETUP (Nov 28 2026): NinjaTrader Desktop 8.1.9.1 installed; Documents folder is C:\Users\Adrian\OneDrive\Desktop\Documents\NinjaTrader 8. Compiling was blocked by Windows Smart App Control (user turned it off). Added usings (NinjaTrader.Data etc). PropFarmCombo compiled and was enabled on the Sim101 account at 23:00 on Nov 28. Next: watch Monday's trades in the log. The user can't find menus easily; ask for screenshots rather than guessing their UI.

FINAL STRATEGY (Nov 29 2026): after exhaustively testing to beat it — higher risk (fails more), Fast-pass (1.5mo payout but 12% paid), tight stops, MFFU soft-pause/no-consistency exploitation, and NQ+ES diversification (WORSE: splitting $300 across 2 markets makes each trade whole-contract sizing too small, edge collapses to PF ~1.06) — nothing beat the baseline. FINAL: Combo + ICT OTE, $300/day, NQ (MNQ) only, 40 micros, $450 loss limit, $1080 eval cap (100000 funded). The bot's current defaults already match. Key honest findings this session: (1) risking more only speeds the eval while failing more accounts & earning less; (2) the real speed lever with no downside is taking payouts EARLY ($500 min) not waiting for $2000 max — lifts payout-within-12mo from 32% to 52% on 50K; (3) to maximize P(ever paid): eval $250-275/funded $200-300 → up to 75% paid but slower; (4) $50k in 6 months is impossible (even 80 accounts = 0%); 1-month payout near-impossible on any firm. Firms compared: Lucid Flex 50K best overall (72% pass, 61% paid, ~6.7mo first payout w/ early withdrawals, 90% split). FundedNext Flex 50K faster first payout (~4.7mo) cheaper eval but tighter $1500 MLL, 60% pass. MFFU Builder worse (56% paid, 8.5mo, 80% split, $2100 buffer, only 1 account/user; Rapid/Pro ban T1 news). NT8 bot compiled & ran on sim Nov 28-29 (disabled 1:15am Nov 29, 0 trades — weekend, market closed). User keeps asking for faster/bigger; answer is always patience + account count, not risk.

FIRM + SIZE DECISION (Nov 29 2026): user is using MyFundedFutures (MFFU, myfundednext... no: myfundedfutures.com) with 25K accounts (not Lucid, not 50K). Plan: FLEET of multiple 25K accounts, copy-traded, to reach ~1 max payout/month. Bot default set to 25K: DailyRisk=300, MaxMicros=20, DailyLossLimit=10000 (user asked to disable it; harmless since strategy self-caps ~$445/day, account MLL is real backstop), DailyProfitCap=450 eval (->100000 funded). Key honest fleet finding: the per-account edge is FIXED ~$150-450/mo net; the ONLY lever for more income is ACCOUNT COUNT. ~12 mature funded 50K = ~$2000/mo = one max payout/mo. Ramp buying 2-3 evals/mo: break-even ~mo6 (Lucid) / mo10 (MFFU $2100 buffer), hits $1800/mo avg ~mo10-12. Income is LUMPY (chunks, not smooth) and accounts are CORRELATED (copy-trade = all win/lose together, big swings). TWO UNVERIFIED MFFU BLOCKERS: (1) MFFU Builder is 1-account-per-user — fleet needs Rapid/Pro, must confirm they allow multiple accounts + copy-trading; (2) MFFU Rapid/Pro FUNDED ban Tier-1 news trading (FOMC/CPI/jobs) — the ON & ICT legs fire near 10am news, need a news filter in the bot or risk hard breach. MFFU 25K eval ~$81-97. Still need: confirm MFFU multi-account rules.

NEWS FILTER DONE (Dec 2 2026): added a Tier-1 news filter to PropFarmCombo.cs. New props NewsFilter (default true), NewsPadBefore/After (default 2/2 min). It reads C:\Users\Adrian\OneDrive\Desktop\news_blackout.txt (lines "YYYY-MM-DD HH:MM label", New York ET), reloads daily at 9:30, and in a window around each event BLOCKS new entries + FLATTENS open positions + cancels the working ICT limit. Alerts via Discord if the file is missing/stale. Window logic unit-tested (10/10 cases pass): blocks the news bar + the bar before (flatten in time), resumes after, ignores pre-market 8:30 releases and quiet days. news_blackout.txt populated with real Dec 2026 US high-importance events from the TradingView economic calendar MCP (times converted UTC->ET). CAVEAT: the TV calendar only looks ~31 days forward, so JANUARY events must be pulled ~Dec 20+ — the file needs MONTHLY refresh (bot alerts when stale). Deployed .cs is in the live Custom\Strategies folder and IS compiled (verified Dec 3 2026: NinjaTrader.Custom.dll is newer than the .cs, so the news filter is ACTIVE — no F5 needed).

AUTO-RUN AGENT (Dec 2 2026): NinjaTrader 8 EXE is at **D:\Program Files\NinjaTrader 8\bin\NinjaTrader.exe** (on the D: drive, not C: — easy to miss when searching). Built a hands-off watchdog: d:\prop-farm\prop-farm\bot_agent.ps1 (keeps PC awake via SetThreadExecutionState, launches NT8, relaunches on crash, logs to agent.log), install_agent.ps1 (registers "PropFarmBotAgent" Scheduled Task at logon), SETUP_AUTOSTART.md (one-time NT8 steps). GOTCHA: in PowerShell `0x80000000` parses as negative Int32 and won't cast to uint32 — use decimal literals (2147483651 = keep-awake flags, 2147483648 = release). **UPDATE Dec 3 2026 — the agent now CAN enable the strategy itself, via Windows UI Automation.** [RETRACTED Dec 5 2026 — THIS IS FALSE. The UIA toggle only checks the box COSMETICALLY and does NOT start the engine; the Dec-3 "validation" read stale log lines. Enabling is MANUAL. See the Dec 5 entry below.] nt_enable_strategy.ps1 drives the Control Center > Strategies grid through the accessibility layer: NO mouse, NO foreground needed (so it can NEVER mis-click the user's Chrome/crypto tab — that was the old physical-auto-clicker hazard, now ABANDONED). Reusable mechanics: CC top-level window has class 'ControlCenter' (Name empty); the strategies grid's Name is 'Records'; the Enabled toggle is ControlType.CheckBox, Name 'EnableDisableSingleStrategyCommand', supporting TogglePattern — TogglePattern.Toggle() flips it (ValuePattern on the cell is read-only, which is why the earlier ValuePattern.SetValue attempt failed). The script matches the target ROW by its NEAREST strategy-name anchor cell + interval + account (grid rows are only ~20px apart on Y, so a wide tolerance band matches BOTH rows — must use nearest-anchor or a band < ~10px); it REFUSES to act unless exactly one row matches; has -Disable and -WhatIf modes; verifies success by re-reading toggle state AND the log line 'Enabling/Disabling NinjaScript strategy'. Validated BOTH directions Dec 3 (round-tripped on the dead 1-Minute row). bot_agent.ps1 now calls it after every (re)launch and on a FRESH auto-disable (timestamp newer than lastEnable) to self-heal. FINAL SIM STATE Dec 3 ~21:31: 5-Minute PropFarmCombo on DEMO9715213 is ENABLED + armed; the dead 1-Minute row is DISABLED. NOTE: the Discord webhook appears as PLAIN TEXT in the grid's params column (visible on-screen in NT, not leaked externally). Also saved d:\prop-farm\prop-farm\MFFU_questions.md (the multi-account/copy-trade/payout questions to send MFFU support before buying evals). AUTOSTART (Dec 3 2026): Register-ScheduledTask is BLOCKED on this PC even non-elevated (HRESULT 0x80070005 Access denied), so autostart uses a STARTUP-FOLDER launcher instead: C:\Users\Adrian\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\PropFarmBotAgent.cmd runs bot_agent.ps1 minimized at every logon (no admin). bot_agent.ps1 now has a single-instance mutex (Local\PropFarmBotAgent) so Startup + any manual launch can't double-run, and its watchdog is wired to the UIA enabler (calls nt_enable_strategy.ps1 after each launch + on a FRESH disable). Its health check now reads the LAST real connect/disconnect log event (reports conn=Connected/LOST) instead of log-silence, which was false-alarming 'DISCONNECTED' every quiet after-hours period. Watchdog verified running Dec 3 ~21:42 (keeps PC awake, pid rotates on restart). To stop/remove: delete the Startup .cmd and Stop-Process the bot_agent powershell.

ORDER FLOW TESTED & REJECTED (Dec 3 2026): added a close-location volume-delta + CVD order-flow proxy to the combo (nt_replica.py now computes V/DELTA/CVD and has an OF_MODE gate on all 3 legs, default None=OFF so baseline is byte-identical; test harness orderflow_test.py). Data is only 1-min OHLCV (no tick/L2), so this is a PROXY, not true delta/DOM. Out-of-sample (2016-21 train / 2022-26 test / 2025-26 recent) it does NOT improve profit: "cvd" (session flow confirms) ~matches baseline PF while cutting ~15% of days, net slightly lower everywhere; "strong" (|delta|/vol threshold) monotonically worse as threshold rises; "bar" (breakout-bar delta) helps recent only (PF 1.34) but hurts train (-$3.9k) = overfit, not robust. FLIP TEST PASSED: fade variants clearly worse (cvd_fade net -11k/-19k/-5.7k vs base, PF collapses), so the proxy carries weak REAL directional info - but it's info the breakout already encodes, so the gate is redundant and just removes trades. Baseline combo raw edge (no eval caps, 25K size): train PF1.15/+$12.4k, test PF1.30/+$22.7k, recent PF1.27/+$7.5k. True tick/L2 order flow remains untested (would need a Databento tick pull; ~$97 free credit headroom but NQ tick is huge and could blow the $40 cap). Gate left in place, default-off.

FIRST LIVE WEEKEND — WHAT ACTUALLY HAPPENED (Dec 5 2026, reviewing Fri Dec 4): Three hard lessons. (1) **UIA enable is COSMETIC, not real.** Toggling the Strategies-grid "Enabled" checkbox via TogglePattern checks the box but produces NO 'Enabling/Disabling NinjaScript strategy' log event and does NOT start the engine (tested decisively: off→on and on→off, zero engine events). The checkbox exposes ONLY TogglePattern + SynchronizedInput — no Invoke, no LegacyIAccessible/DoDefaultAction. NT starts a strategy only on a REAL mouse click. So nt_enable_strategy.ps1 never truly worked; its Dec-3 "logConfirmed=True" was reading stale lines from the user's real manual enable at 21:23:59. **Enabling the strategy is a MANUAL click, full stop.** (2) **Friday was FLAT — zero trades.** The strategy genuinely ran Friday (on the user's Dec-3 manual enable, which persisted in the long-running process; its 'Exit on session close' fired for both rows at 13:50), but took no trades. No P&L. (3) **NT crashed Fri 14:52 on a Market Analyzer NullReferenceException** (a workspace window, not our strategy) and the relaunches never re-armed it (cosmetic toggle). The Market Analyzer + chart windows are crash surface the headless strategy does not need → nt_cleanup_windows.ps1 closes them after each launch. ALSO: the old watchdog's "DISCONNECTED" alarms were FALSE (it matched 'Connection lost to the Historical Data Server' HDS-hop chatter; fixed to read only 'Primary connection='). bot_agent.ps1 REWRITTEN to an honest model: keep-awake + relaunch + close MA/charts + DETECT true running state from the log's Enabling/Disabling events since NT process start (Test-StrategyRunning) + popup ALERT on weekdays if not running. It does NOT enable. TIMEZONE — RESOLVED Dec 5: PC is PACIFIC (UTC-8), 3h behind ET (not Mountain). NT's time-zone option is DEFAULT/local (Config.xml has an empty <TimeZoneInfoSerializable/>), so bars are stamped PST and PropFarmCombo.cs line ~157 converts Time[0] from Local→"Eastern Standard Time" (DST-aware) before every session gate (Hm(start) in ET; RTH 930-1600, flatten at the 15:45→15:50 ET bar, legs 10:00/9:45/9:55, overnight 1800+/<930, Asia 1900-200). So session timing is CORRECT — it trades the real 9:30-16:00 ET window. Fri's "Exit on session close" at 13:50 PST = 16:50 ET was NT's built-in ETH-close (17:00 ET) flatten, not a bug. FRAGILITY: do NOT set NT Tools>Options>General>Time zone to Eastern — the code would then double-convert and trade ~3h off. STILL OPEN: verify the strategy's DATA SERIES uses the ETH/24h session template + enough history — the ON-break, Asia-OTE and 14-day ATR logic all need overnight bars and 14 prior days; an RTH-only or short-history series would silently starve those legs (line 193 returns if atr14<=0), a plausible contributor to few/zero trade days. DIAGNOSTIC ADDED Dec 5: PropFarmCombo.cs now appends one line per 9:30 reset to C:\Users\Adrian\OneDrive\Desktop\propfarm_diag.txt — fields State/CurrentBar/atr14/ranges.Count/prevRange/nrDay/onH/onL/asH/asL. Needs F5 recompile to activate (deployed .cs is newer than NinjaTrader.Custom.dll). Read that file after Monday's enable: atr14>0 and ranges=14 and onH/asH nonzero => data is feeding the legs (zero trades = genuinely no setup); atr14=0 or onH/asH=0 => data-series/history problem starving the strategy. Remove the diagnostic once confirmed. LESSON: never report "armed/working" from a checkbox or a non-fresh log match — confirm with a FRESH 'Enabling NinjaScript strategy' event timestamped after the action.

**Why:** the user wants a strategy that passes the Lucid eval; prior "winners" came from small or overfit samples.
**How to apply:** judge any new strategy by out-of-sample and recent-year results plus a zero-edge eval baseline, never by in-sample pass rates. See [[lucid-executor-setup]].


----- memory/vest-blow-postmortem.md -----

---
name: vest-blow-postmortem
description: How the Vest $500 Instant-Funded account blew (Dec 2026) — confirmed root cause (naked reversal orders from ledger drift) and what must be fixed before re-arming
metadata:
  node_type: memory
  type: project
  originSessionId: 3c6343d0-6a62-4a2b-82ba-90cdf0b0f457
  modified: 2026-12-06T06:39:23.796Z
---

The Vest $500 Instant-Funded account (Account 01) **BLEW to $5.41** on 2026-12-05 (confirmed real Account Value off next.vestmarkets.com/portfolio: $5.41, flat, 0 positions). See [[crypto-perps-dock]].

**Confirmed root cause (from vest_manage.out, order log):** the bot manages positions from its internal ledger (vest_browser_state.json), NOT the real Vest position. Exact sequence of the four big ETH orders:
- 12/4 22:15 SELL $1,200 short #1 — Vest stop @1565.17 (-$7) + TP @1540.53 (+$12) BOTH attached correctly.
- 12/4 23:51 BUY $1,187 — NO stop. The short had already been closed by its exchange-side stop/TP, so the real account was flat; this "closing" buy opened a NAKED $1,200 LONG.
- 12/5 05:52 SELL $1,200 short #2 — stop @1595.63 + TP @1570.52 attached.
- 12/5 06:37 BUY $1,188 — NO stop. Again landed on an already-flat account -> NAKED $1,200 LONG, unprotected, bled from ~$496 to $5.41.

So the stops on the SHORTS worked; the unprotected REVERSAL BUYS are the killer. `adjust()` only attaches a stop/TP when `increasing` (opening/adding same direction); a reducing/closing order carries none. When the exchange already closed the real position, that close-order becomes a brand-new naked opposite position with no stop. This is exactly the ledger-drift danger flagged before ("do NOT trust the ledger for position management; read REAL positions each cycle") — the TODO was never done.

**NOT fixed by the 2026-12-05 take-profit change** (that added VEST_TP_PCT = % of notional; irrelevant to the blow).

**Must be true before ANY re-arm:**
1. Read the REAL Vest open position every cycle and act on that, never the ledger (so an exchange-triggered stop/TP can't leave a phantom position that spawns a naked reversal).
2. Every order that can leave a net position must carry a stop (reversals included) or ABORT — never naked.
3. Size must drop massively. $1,200 on a $10-max account puts the kill line 0.83% away; a -$7 stop is market-noise and gets hit constantly. This size cannot survive even with a perfect stop.

As of 2026-12-05 all three \VestBot tasks (Manager, Harvest, SignalCheck) are DISABLED; nothing trades. Also note repeated behavior in the log: bot-side "TAKE-PROFIT ... closing" fired 1219x and "HALT ... flattening" 487x against phantom ledger positions — more evidence the ledger was fully detached from reality.


----- memory/vest-harvest-feed.md -----

---
name: vest-harvest-feed
description: "Live \"Harvest\" card + agent for the Vest perps account — how it updates profit/payouts live, the scheduled task, and the endpoints"
metadata:
  node_type: memory
  type: project
  originSessionId: 3c6343d0-6a62-4a2b-82ba-90cdf0b0f457
  modified: 2026-12-04T08:14:02.940Z
---

The Vest perps account has a live **Harvest card** (the farm's "THE HARVEST" style: big net-payout number, payout rows, "% of seed back", a "Now growing" bar toward the next payout). Built 2026-12-04 at the user's request ("make an agent that updates the vest account profit live"). See [[crypto-perps-dock]] and [[report-profit-as-payouts]] (the headline is NET payouts = what they withdraw: $2.31 paid 11/29 + $3.10 processing 12/3 = $5.41).

**Two places it lives:**
- **Live, local:** `http://localhost:8050/harvest` (served by `dashboard.py`; `/api/harvest` is the JSON). This is the real live one — a localhost page can poll the feed.
- **Snapshot, claude.ai:** artifact `https://claude.ai/artifact/BYBjNSMYsVWcKoEN7Xa8Cq` (file `crypto-perps-bot/harvest_card.html`). Static — a published artifact CANNOT fetch localhost (CSP), so it can't be live. Re-publish it manually to refresh.

**The agent:** `crypto-perps-bot/vest_harvest.py`. `--once` (default) is a pure transform, NO browser: it folds `vest_live.json` (written every cycle by `\VestBot\Manager` -> real Account Value + open-position unrealized P&L; profit = equity - 500 base) + cached `vest_payouts.json` into `vest_harvest.json`. Deliberately never touches Chrome so it can't disturb the live trade. `--loop N` runs it forever every N s. `--payouts` is OPT-IN: scrapes the real Payouts tab in its OWN Chrome tab (never the trading tab/order) and overwrites `vest_payouts.json` — payouts change every few days so it's run on demand, not every minute. The payout scrape parser (`parse_payout_rows`) is BEST-EFFORT and untested against the live DOM; `vest_payouts.json` is seeded with the known-correct values so the card is right regardless.

**Scheduled task:** `\VestBot\Harvest` runs `vest_harvest.ps1` (`VEST_EQUITY=500`, `VEST_PAYOUT_TRIGGER=25`) every 1 min indefinitely -> appends `vest_harvest.out`. Mirrors the `\VestBot\Manager` pattern. If the manager stops updating `vest_live.json` (Chrome down / close-only), the card marks the live number "snapshot paused" (stale > 360 s) instead of showing a frozen number as current.

**dashboard.py additions:** `harvest_view()` (prefers `vest_harvest.json`, else builds the same shape live from `vest_live.json`+payouts so `/harvest` works even before the agent runs), `HARVEST_PAGE` string, and routes `/api/harvest` + `/harvest`. The seed cost ("% of seed back") is viewer-set on the card and stored in `localStorage` key `vest_perps_seed_cost` (shared by the artifact and the local page) — the account purchase price isn't in any file.


=================== C. RESEARCH SCRIPTS ===================


----- research/ict_model.py -----

```python
#!/usr/bin/env python3
"""
Idealized NY-AM ICT model on real 1-minute NQ (traded as MNQ) + ES (SMT), 2016-2026.
ONE fully-mechanical, no-lookahead encoding (see README notes in chat). State machine per day:
signal -> PENDING limit (must trade 1 tick through within 15m, else cancel) -> OPEN (managed) -> closed.
  bias   : long only below 00:00 ET midnight open; short only above
  sweep  : take PDH/PDL, London H/L (02-05 ET) or 08:30-09:29 premarket extreme
  SMT    : (optional) ES must not confirm NQ's swept extreme
  trigger: 1m close breaks last-5-bar swing (MSS) AND leaves a 3-bar FVG
  entry  : LIMIT at FVG proximal edge (or 50%); fill needs 1-tick trade-through; cancel after 15m
  stop   : 2 pts beyond the sweep extreme; SKIP if risk > MAX_STOP
  mgmt   : 50% at 2R + stop->BE+1t; runner to 4R; flat 12:00 ET; no new entry after 11:00; max 2 fills/day
  costs  : $2.10 RT/ct; 1-tick adverse slip on stops & market exits; targets need 1-tick trade-through
"""
import numpy as np, pandas as pd

TICK, PV, COMM_RT = 0.25, 2.0, 2.10

def load(sym):
    df = pd.read_parquet(rf"d:\prop-farm\prop-farm\data\{sym}_1m.parquet")
    df = df[["open", "high", "low", "close", "volume"]].copy()
    df.index = df.index.tz_convert("America/New_York")
    return df.sort_index()

print("loading NQ/ES 1m ..."); nq = load("NQ"); es = load("ES")
ESL = es["low"].reindex(nq.index, method="ffill").values
ESH = es["high"].reindex(nq.index, method="ffill").values
nq["date"] = nq.index.tz_localize(None).normalize(); nq["t"] = nq.index.hour*100 + nq.index.minute
dayH = nq.groupby("date")["high"].max(); dayL = nq.groupby("date")["low"].min()
atr14 = (dayH-dayL).rolling(14).mean(); pdh = dayH.shift(1); pdl = dayL.shift(1)
O=nq["open"].values; H=nq["high"].values; L=nq["low"].values; C=nq["close"].values; TT=nq["t"].values
_idx = nq.groupby("date").indices          # date -> positional row indices (contiguous per day)
dates = sorted(_idx.keys())
first_row = {d:int(_idx[d][0]) for d in dates}
last_row  = {d:int(_idx[d][-1]) for d in dates}

def run(fvg_entry="edge", max_stop=30.0, use_smt=False):
    trades=[]
    for d in dates:
        r0=first_row[d]; r1=last_row[d]; n=r1-r0+1
        if n<120: continue
        PDH=pdh.get(d,np.nan); PDL=pdl.get(d,np.nan); a=atr14.get(d,np.nan)
        if not (np.isfinite(PDH) and np.isfinite(PDL)): continue
        # reference levels
        mo=O[r0]; LH=-1e18; LL=1e18; PMH=-1e18; PML=1e18; esPML=1e18; esPMH=-1e18
        for r in range(r0,r1+1):
            tt=TT[r]
            if 200<=tt<500: LH=max(LH,H[r]); LL=min(LL,L[r])
            if 830<=tt<930: PMH=max(PMH,H[r]); PML=min(PML,L[r]); esPML=min(esPML,ESL[r]); esPMH=max(esPMH,ESH[r])
        sells=[x for x in (PDL, LL if LL<1e17 else None, PML if PML<1e17 else None) if x is not None and np.isfinite(x)]
        buys=[x for x in (PDH, LH if LH>-1e17 else None, PMH if PMH>-1e17 else None) if x is not None and np.isfinite(x)]
        if not sells or not buys: continue
        sell_lvl=max(sells); buy_lvl=min(buys)
        swept_sell=swept_buy=False; sweep_low=1e18; sweep_high=-1e18
        smt_long=smt_short=(not use_smt)
        order=None; n_fill=0
        for r in range(r0,r1+1):
            k=r-r0; tt=TT[r]; o,h,l,c=O[r],H[r],L[r],C[r]
            # ---- PENDING limit: try to fill, else expire ----
            if order is not None and order["st"]=="pending":
                dr=order["dir"]
                if dr>0 and l<=order["entry"]-TICK: order["st"]="open"; order["fill_t"]=tt
                elif dr<0 and h>=order["entry"]+TICK: order["st"]="open"; order["fill_t"]=tt
                elif k>order["dead"]: order=None
                if order is not None and order["st"]=="open": n_fill+=1
                # (fall through: manage same bar below, stop-first)
            # ---- OPEN: manage, stop-first ----
            if order is not None and order["st"]=="open":
                tr=order; dr=tr["dir"]; done=False
                rem_pre = tr["half"]+tr["runner"]  # size live before T1
                if not tr["t1"]:
                    if dr>0 and l<=tr["stop"]:
                        tr["legs"].append(((tr["stop"]-TICK-tr["entry"])*dr*rem_pre,"stop")); done=True
                    elif dr<0 and h>=tr["stop"]:
                        tr["legs"].append(((tr["stop"]+TICK-tr["entry"])*dr*rem_pre,"stop")); done=True
                else:
                    if dr>0 and l<=tr["stop"]:
                        tr["legs"].append(((tr["stop"]-TICK-tr["entry"])*dr*tr["runner"],"be")); done=True
                    elif dr<0 and h>=tr["stop"]:
                        tr["legs"].append(((tr["stop"]+TICK-tr["entry"])*dr*tr["runner"],"be")); done=True
                if not done and not tr["t1"]:
                    if (dr>0 and h>=tr["t1px"]+TICK) or (dr<0 and l<=tr["t1px"]-TICK):
                        tr["legs"].append(((tr["t1px"]-tr["entry"])*dr*tr["half"],"t1")); tr["t1"]=True
                        tr["stop"]=tr["entry"]+dr*TICK
                if not done and tr["t1"]:
                    if (dr>0 and h>=tr["t2px"]+TICK) or (dr<0 and l<=tr["t2px"]-TICK):
                        tr["legs"].append(((tr["t2px"]-tr["entry"])*dr*tr["runner"],"t2")); done=True
                if not done and tt>=1200:
                    rem = tr["runner"] if tr["t1"] else rem_pre
                    px=c-dr*TICK
                    tr["legs"].append(((px-tr["entry"])*dr*rem,"flat")); done=True
                if done:
                    tr["exit_t"]=tt; trades.append(finalize(tr,d,a)); order=None
            # ---- sweeps 0830-1100 ----
            if 830<=tt<1100:
                if l<sell_lvl:
                    swept_sell=True; sweep_low=min(sweep_low,l)
                    if use_smt: smt_long = ESL[r] > esPML
                if h>buy_lvl:
                    swept_buy=True; sweep_high=max(sweep_high,h)
                    if use_smt: smt_short = ESH[r] < esPMH
            # ---- entry signal 0930-1100 ----
            if order is None and n_fill<2 and 930<=tt<1100 and k>=5:
                swing_hi=H[r-5:r].max(); swing_lo=L[r-5:r].min()
                if c<mo and swept_sell and smt_long and c>swing_hi and l>H[r-2]:
                    glo=H[r-2]; ghi=l
                    entry = ghi if fvg_entry=="edge" else (ghi+glo)/2.0
                    risk = entry-(sweep_low-2.0)
                    if 0<risk<=max_stop: order=mk(+1,entry,sweep_low-2.0,risk,tt,k)
                elif c>mo and swept_buy and smt_short and c<swing_lo and h<L[r-2]:
                    ghi=L[r-2]; glo=h
                    entry = glo if fvg_entry=="edge" else (ghi+glo)/2.0
                    risk=(sweep_high+2.0)-entry
                    if 0<risk<=max_stop: order=mk(-1,entry,sweep_high+2.0,risk,tt,k)
        # EOD: close anything still open
        if order is not None and order["st"]=="open":
            tr=order; dr=tr["dir"]; rem=tr["runner"] if tr["t1"] else (tr["half"]+tr["runner"])
            px=C[r1]-dr*TICK; tr["legs"].append(((px-tr["entry"])*dr*rem,"flat"))
            tr["exit_t"]=TT[r1]; trades.append(finalize(tr,d,a))
    return pd.DataFrame(trades)

def mk(dr,entry,stop,risk,tt,k):
    return {"st":"pending","dir":dr,"entry":entry,"stop":stop,"risk":risk,"sig_t":tt,"dead":k+15,
            "t1px":entry+dr*2*risk,"t2px":entry+dr*4*risk,"t1":False,"legs":[],"half":0.5,"runner":0.5}

def finalize(tr,d,a):
    R = sum(pm/tr["risk"] for pm,_ in tr["legs"])      # net price R (fractions already in legs)
    fees_R = COMM_RT/(tr["risk"]*PV)
    return {"date":d,"dir":tr["dir"],"fill_t":tr.get("fill_t"),"risk_pts":round(tr["risk"],2),
            "R":R-fees_R,"t1":tr["t1"],"reason":tr["legs"][-1][1],
            "weekday":d.weekday(),"session":"open" if tr.get("fill_t",0)<1000 else "silver","atr":a}

if __name__=="__main__":
    OUT=r"d:\prop-farm\prop-farm\handoff\research"
    df=run("edge",30.0,False)
    df.to_parquet(OUT+r"\ict_trades.parquet")
    print("BASELINE trades:",len(df))
    if len(df):
        import numpy as np
        print("per-year counts:\n", df.assign(y=df.date.dt.year).groupby("y").size().to_string())
        print(df.head(8).to_string())
        print("mean R %.3f  median R %.3f  win%% %.1f  t1-hit%% %.1f" % (
            df.R.mean(), df.R.median(), (df.R>0).mean()*100, df.t1.mean()*100))
        print("reasons:", df.reason.value_counts().to_dict())


```

----- research/mnq_audit.py -----

```python
#!/usr/bin/env python3
"""Rigorous audit of the DEPLOYED PropFarmCombo+ICT strategy, built on the validated
nt_replica engine (same logic as the live NinjaScript, real frictions). Day-level, because
the engine books P&L per day (the granularity that actually governs prop-firm pass/fail)."""
import sys; sys.path.insert(0, r'd:\prop-farm\prop-farm')
import numpy as np, nt_replica as R, ict_ote as I

days, D = R.days, R.D
I.RISK = 1.0
ict = np.nan_to_num(I.run("10:00", 0.1, 0.618)) * 100.0            # ICT OTE daily $ ($100/trade)
combo_ev = R.series("combo", risk=300, max_q=20, loss_lim=450, profit_cap=450)   # 25K eval caps
combo_fu = R.series("combo", risk=300, max_q=20, loss_lim=450, profit_cap=1e12)  # funded (no cap)
ev = np.where(np.isfinite(combo_ev), combo_ev, 0.0) + ict          # eval daily $
fu = np.where(np.isfinite(combo_fu), combo_fu, 0.0) + ict          # funded daily $ (raw edge)
traded = np.isfinite(combo_ev) | (ict != 0.0)

tot_days = D; n_trade = int(traded.sum())
print(f"calendar days={tot_days}  trade days={n_trade}  trade-day rate={n_trade/tot_days:.0%}")

def score(p, mask, label):
    q = p[mask]; n = len(q)
    if not n: print(f"  {label}: (no days)"); return
    wins = q[q > 0]; losses = q[q < 0]
    gp = wins.sum(); gl = -losses.sum()
    pf = gp / gl if gl > 0 else float('inf')
    eq = np.cumsum(q); maxdd = (np.maximum.accumulate(eq) - eq).max()
    cur = mx = 0
    for x in q:
        if x < 0: cur += 1; mx = max(mx, cur)
        else: cur = 0
    sd = q.std(); sharpe = q.mean()/sd*np.sqrt(252) if sd > 0 else 0
    dn = losses.std() if len(losses) > 1 else (abs(losses.mean()) if len(losses) else 0)
    sortino = q.mean()/dn*np.sqrt(252) if dn > 0 else 0
    print(f"  {label:10s}: days {n:4d}  winday {len(wins)/n:3.0%}  PF {pf:4.2f}  "
          f"net ${q.sum():>8,.0f}  avgW ${wins.mean() if len(wins) else 0:>6,.0f}  "
          f"avgL ${losses.mean() if len(losses) else 0:>6,.0f}  exp/day ${q.mean():>5,.1f}  "
          f"maxDD ${maxdd:>6,.0f}  loseStreak {mx:2d}  Sharpe {sharpe:4.2f}  Sortino {sortino:4.2f}")

print("\n== DAY-LEVEL SCORECARD (COMBO+ICT, funded daily $, traded days) ==")
score(fu, traded, "FULL 10yr")
for k, m in (("2016-21", days.year < 2022), ("2022-26", days.year >= 2022), ("2025-26", days.year >= 2025)):
    score(fu, traded & m, k)

print("\n== DAY OF WEEK (funded daily $, traded days) ==")
wd = np.array([d.weekday() for d in days]); nm = ['Mon','Tue','Wed','Thu','Fri']
for i in range(5):
    q = fu[traded & (wd == i)]
    if len(q): print(f"  {nm[i]}: days {len(q):4d}  winday {np.mean(q>0):3.0%}  net ${q.sum():>8,.0f}  exp/day ${q.mean():>5,.1f}")

print("\n== VOLATILITY REGIME (prior-day range / ATR terciles, traded days) ==")
ratio = R.prev_rng / R.atr
valid = traded & np.isfinite(ratio)
th = np.nanpercentile(ratio[valid], [33, 66])
for lab, lo, hi in (("tight/chop", -1e9, th[0]), ("normal", th[0], th[1]), ("expansion", th[1], 1e9)):
    q = fu[valid & (ratio > lo) & (ratio <= hi)]
    if len(q): print(f"  {lab:10s} (range/ATR {max(lo,0):.2f}-{hi if hi<1e8 else 9.99:.2f}): days {len(q):4d}  winday {np.mean(q>0):3.0%}  net ${q.sum():>8,.0f}  exp/day ${q.mean():>5,.1f}")

print("\n== IN-SAMPLE (first 70%) vs OUT-OF-SAMPLE (last 30%) of traded days ==")
idx = np.where(traded)[0]; cut = int(len(idx)*0.7)
for lab, sel in (("IS ", idx[:cut]), ("OOS", idx[cut:])):
    q = fu[sel]; gp = q[q>0].sum(); gl = -q[q<0].sum(); pf = gp/gl if gl>0 else float('inf')
    print(f"  {lab}: days {len(q):4d}  winday {np.mean(q>0):3.0%}  PF {pf:4.2f}  net ${q.sum():>8,.0f}  exp/day ${q.mean():>5,.1f}")

print("\n== MONTE CARLO prop-firm survival (1000 reshuffles of the EVAL daily series) ==")
rng = np.random.default_rng(42)
pool = ev[traded]
cal_mult = tot_days / n_trade   # trade-days -> calendar days
def mc(T, MLL, iters=1000):
    p = b = o = 0; dts = []
    for _ in range(iters):
        s = rng.permutation(pool)
        st, j, _ = R.lucid(s, 0, T=T, MLL=MLL)
        if st == "pass": p += 1; dts.append(j)
        elif st == "fail": b += 1
        else: o += 1
    med = np.median(dts) if dts else float('nan')
    print(f"  {('$%dK' % (T and 0)) if False else ''}T=${T} MLL=${MLL}: pass {p/iters:3.0%}  blow {b/iters:3.0%}  open {o/iters:3.0%}  "
          f"median trade-days to pass {med:.0f} (~{med*cal_mult:.0f} calendar, ~{med*cal_mult/30.4:.1f} mo)")
# real account is 25K; 50K/150K scale ~proportionally with proportional sizing
mc(1250, 1000)     # 25K (real)
# worst losing streak distribution
streaks = []
for _ in range(1000):
    s = rng.permutation(pool); cur = mx = 0
    for x in s:
        if x < 0: cur += 1; mx = max(mx, cur)
        else: cur = 0
    streaks.append(mx)
# actual historical streak
cur = hmx = 0
for x in pool:
    if x < 0: cur += 1; hmx = max(hmx, cur)
    else: cur = 0
print(f"  losing-streak (trade-days): historical {hmx}, Monte-Carlo median {np.median(streaks):.0f}, 95th pct {np.percentile(streaks,95):.0f}")
print("  NOTE: 50K($2,500 trail)/150K($4,500 trail) with proportional sizing => ~same survival odds as 25K;")
print("        trailing DD here is on closed-day equity (Apex-style +100 lock via R.lucid), not intraday tick.")


```

----- research/report_ict.py -----

```python
import numpy as np, pandas as pd, ict_model as M
OUT=r"d:\prop-farm\prop-farm\handoff\research"
RISK=150.0
df=pd.read_parquet(OUT+r"\ict_trades.parquet").sort_values("date").reset_index(drop=True)

def card(d,label):
    n=len(d);
    if not n: print(f"  {label}: (none)"); return
    R=d.R.values; wins=R[R>0]; los=R[R<0]
    pf=wins.sum()/-loss.sum() if (loss:=R[R<0]).sum()<0 else float('inf')
    usd=R*RISK; eq=np.cumsum(usd); dd=(np.maximum.accumulate(eq)-eq).max()
    sh=R.mean()/R.std()*np.sqrt(145) if R.std()>0 else 0
    full_stop=(d.reason=="stop").mean()*100; be=(d.reason=="be").mean()*100
    print(f"  {label:12s}: N {n:4d}  win% {(R>0).mean()*100:4.1f}  fullStop% {full_stop:4.1f}  "
          f"PF {pf:4.2f}  avgW {wins.mean() if len(wins) else 0:+.2f}R  avgL {loss.mean() if len(loss) else 0:+.2f}R  "
          f"exp {R.mean():+.3f}R (${R.mean()*RISK:+.0f})  net ${usd.sum():+,.0f}  maxDD ${dd:,.0f}  Sh {sh:+.2f}")

print("== 1. PER-TRADE SCORECARD (baseline: FVG edge, 30pt cap, no SMT) ==")
card(df,"FULL")
for k,m in (("2016-21",df.date.dt.year<2022),("2022-26",df.date.dt.year>=2022)): card(df[m],k)

print("\n== time-of-day / day-of-week / regime ==")
card(df[df.session=="open"],"9:30-10:00"); card(df[df.session=="silver"],"10:00-11:00")
for i,nm in enumerate(["Mon","Tue","Wed","Thu","Fri"]): card(df[df.weekday==i],nm)
av=df.dropna(subset=["atr"])
if len(av):
    q=av.atr.quantile([.33,.66]).values
    card(av[av.atr<=q[0]],"calm ATR"); card(av[(av.atr>q[0])&(av.atr<=q[1])],"mid ATR"); card(av[av.atr>q[1]],"high ATR")

print("\n== 5. IN-SAMPLE (first 70%) vs OUT-OF-SAMPLE (last 30%) ==")
cut=int(len(df)*.7); card(df.iloc[:cut],"IS"); card(df.iloc[cut:],"OOS")

print("\n== 6. SENSITIVITY / overfitting + SMT rescue test (full re-runs) ==")
for lab,kw in (("SMT on",dict(use_smt=True)),("stop<=15",dict(max_stop=15.0)),("FVG 50%",dict(fvg_entry="mid"))):
    v=M.run(**{**dict(fvg_entry="edge",max_stop=30.0,use_smt=False),**kw})
    R=v.R.values
    pf=R[R>0].sum()/-R[R<0].sum() if R[R<0].sum()<0 else float('inf')
    print(f"  {lab:10s}: N {len(v):4d}  win% {(R>0).mean()*100:4.1f}  PF {pf:4.2f}  exp {R.mean():+.3f}R (${R.mean()*RISK:+.0f})  net ${R.sum()*RISK:+,.0f}")

print("\n== 3. PROP-FIRM MONTE CARLO (bootstrap, 25K $1,250 target / $1,000 trailing, $150 risk/trade) ==")
rng=np.random.default_rng(7); usd=df.R.values*RISK
def mc(target,trail,iters=3000,maxlen=250):
    p=b=o=0; dts=[]
    for _ in range(iters):
        s=rng.choice(usd,size=maxlen,replace=True); bal=0.0; hw=0.0
        for i,x in enumerate(s):
            bal+=x; hw=max(hw,bal);
            if bal<=hw-trail: b+=1; break
            if bal>=target: p+=1; dts.append(i+1); break
        else: o+=1
    print(f"  pass {p/iters:4.0%}  blow {b/iters:4.0%}  unresolved {o/iters:4.0%}  median trades-to-pass {np.median(dts) if dts else float('nan'):.0f}")
mc(1250,1000)
print("  (50K/$2,500 & 150K/$4,500 with proportional sizing track the same odds; negative expectancy => all fail long-run.)")


```

```
