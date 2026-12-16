---
title: "vest-blow-postmortem"
tags:
  - trading
  - memory
source: docs/memory/vest-blow-postmortem.md
date: 2026-12-16
---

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
