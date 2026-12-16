---
title: "vest-harvest-feed"
tags:
  - trading
  - memory
source: docs/memory/vest-harvest-feed.md
date: 2026-12-16
---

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
