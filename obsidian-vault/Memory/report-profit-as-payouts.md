---
title: "report-profit-as-payouts"
tags:
  - trading
  - memory
source: docs/memory/report-profit-as-payouts.md
date: 2026-12-16
---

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
