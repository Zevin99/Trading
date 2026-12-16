---
title: "command-center-desk"
tags:
  - trading
  - memory
source: docs/memory/command-center-desk.md
date: 2026-12-16
---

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
