---
title: "tradovate-tradingview-bridge"
tags:
  - trading
  - memory
source: docs/memory/tradovate-tradingview-bridge.md
date: 2026-12-16
---

---
name: tradovate-tradingview-bridge
description: Live stack for real trading — TradingView (signals) -> webhook -> Tradovate (broker). Files, safety, and the data-plan finding.
metadata:
  node_type: memory
  type: project
---

**Intended live stack (confirmed by the user 2026-12-10):** TradingView is the
PLATFORM (charts + Pine strategy + alerts); Tradovate is the BROKER (execution).
Automation model chosen: **fully automated bridge** — a TradingView alert fires a
webhook that an order relay routes to the Tradovate REST API. Demo-first always.

**Files (in `farm/`):**
- `tradovate_client.py` — Tradovate/NinjaTrader REST client. Auth via
  `/auth/accesstokenrequest` (demo `demo.tradovateapi.com/v1`, live
  `live.tradovateapi.com/v1`; ~80-min token cached to `runtime/tradovate_token.json`,
  renewed). account/balance/position reads; guarded place/liquidate. SAFE BY
  DEFAULT: demo host unless `TRADOVATE_ENV=live`; order calls refuse on the kill
  switch (`runtime/TRADING_HALTED`) and on live without `confirm_live=True`.
- `tradovate_webhook.py` — the relay. `serve` runs a 127.0.0.1 HTTP bridge
  (default :8795). POST `/tv/webhook` with JSON `{"secret","action","symbol","qty"}`;
  action long|short|flat (buy/sell aliased). Verifies a shared secret
  (`TV_WEBHOOK_SECRET`), treats signals as a POSITION TARGET (idempotent — resent
  alerts don't stack), clamps to `TRADOVATE_MAX_CONTRACTS`, obeys the kill switch.
  Live is double-locked: `TRADOVATE_ENV=live` AND `TV_ALLOW_LIVE=1`. `selftest`
  passes offline (no key, no network).
- `tradovate_bot.py` — standalone poller (EMA signal) + account reads; writes real
  account state into `state/farm_feed.json` so the :8790 board/Jarvis reflect the
  live (demo) account. `selftest`/`plan` verified offline. The EMA here is a
  placeholder; TradingView is the real signal source.

**Secrets:** what Tradovate calls an "API Key" is a bundle
`{name,password,appId,appVersion,cid,sec}`. NEVER in chat/git. Lives in a local
gitignored `tradovate_creds.json` (see `tradovate_creds.sample.json`) pointed to by
`TRADOVATE_CREDS_FILE`, or the `TRADOVATE_*` env vars. `.gitignore` blocks the creds
bundle + cached token.

**TradingView MCP — what works and what doesn't (found 2026-12-10):**
- CAN: create/validate/**backtest** Pine strategies, search symbols. Symbol is
  `CME_MINI:MNQ1!` (not `CME:MNQ`).
- CANNOT create the webhook alert (TradingView requires verified 2FA for webhooks,
  unavailable to MCP) — the user must create that one alert on tradingview.com with
  the webhook = their tunnel URL and message `{{strategy.order.alert_message}}`.
- **No intraday futures data on this connection's plan:** 15m/5m backtests on
  `CME_MINI:MNQ1!` return 0 trades / buy&hold 0 (no bars). DAILY works. To backtest
  intraday MNQ, the user must enable CME real-time data on their TradingView plan,
  OR develop on an intraday-available proxy (e.g. `NASDAQ:QQQ`) and run the same Pine
  on MNQ live.

**Backtest finding (daily EMA 9/21 + ATR exits, MNQ, 2019-2026):** 60 trades, win
35%, profit factor 0.996, net -$124 (breakeven/losing). Longs +$4,026 / shorts
-$4,151 (shorting the NDX uptrend bleeds). Max DD 16.2% (~$8.5k) — would blow a
Topstep trailing drawdown. NOT deployable; needs a better, intraday strategy before
it's worth saving to the account or going near live.

**Strategy R&D so far (2026-12-10) — develop-on-QQQ-proxy path chosen, trend/momentum:**
All numbers net of modeled commission; judge the proxy by PF / win% / DD%, not $.
- MNQ daily, EMA 9/21 + ATR exits (2019-26, 60 trades): PF 0.996, net ~-$125, DD 16%. Breakeven/losing.
- QQQ 15m, trend-pullback long+gated-short, ATR stop/target (2025-26, 349 trades):
  PF 0.77, net -18.5%, win 29%, DD 21%. Losing; both sides; commission drag from overtrading.
- QQQ 1h, LONG-ONLY, pullback-reclaim entry + 2.5xATR TRAILING stop (2021-26, 147 trades):
  PF 1.19, net +18.6%, win 37%, avg win/loss 2.05, **DD 9.9%**. First positive one, BUT
  buy&hold was +95% same window (massively underperforms), Sharpe ~0, and 9.9% DD still
  blows a ~5% Topstep trailing limit. Not deployable.

**Conclusion (superseded 2026-12-10 by the NY-open ORB below):** naive trend/momentum
entries don't clear costs + the funded-account DD rule. The short-only NY-open ORB
(below) IS the first with a real positive edge. Infrastructure is done and solid.
More blind MCP backtesting risks overfitting. Best paths:
(a) wire a strategy the user ALREADY trusts/tested on TradingView into the bridge (it's
strategy-agnostic), or (b) resume rigorous R&D later (walk-forward / out-of-sample,
realistic MNQ costs+slippage, size to the $ trailing-DD rule). Do NOT go live until a
strategy passes on demo first.

**NY-open ORB (user thesis 2026-12-10: "NY session open is the best time to trade"):**
Saved to `farm/pine/mnq_ny_open_orb.pine` — OR 09:30-10:00 ET, breakout 10:00-11:30 ET,
EMA200 regime filter, 2xATR trailing stop, ONE trade/day, flat by 16:00. Backtested on
NASDAQ:QQQ 15m (2025-05 .. 2026-12, intraday futures data not on this plan so QQQ proxy):
- Both sides, percent_of_equity 100, 0.01% commission: PF 1.08, +3.9%, win 40%, DD 9.9%.
  Split: LONG PF 0.87 (losing), SHORT PF 1.31 (+$3,473). Edge is the SHORT side only.
- SHORT-ONLY, percent_of_equity 100, 0.01% commission (125 trades): **PF 1.46, net
  +$5,463 (+10.9%), win 31%, avg win/loss 3.22, max DD 6.97% (~$3,480), Sharpe 0.18.**
  Commission modeled here ~$13/round-turn (0.01% of a ~$55k position) is ~10x REAL MNQ
  (~$1.24-1.48 RT), so real futures fees would improve net. Slippage NOT modeled (0).
- SHORT-ONLY, fixed qty=1 + $1.24 cash/order: PF 0.56, -$116 -- DISCARD, false reading:
  $1.24 cash on a single ~$600 QQQ share = ~0.4% fee, nonsense; on 1 MNQ micro ($48k
  notional) the same $1.24 is trivial. Lesson: on the QQQ proxy ALWAYS use
  percent_of_equity + percent commission; cash-per-order only makes sense on real MNQ.

PROXY-TO-MNQ TRANSLATION (worked out 2026-12-10): NQ ~24,000, MNQ mult $2/pt ->
1 micro ~= $48k notional ~= 73 QQQ shares. percent_of_equity 100 on $50k holds ~83-94
shares ~= ~1.1-1.3 micros, so the percent run ~= trading ~1 MNQ micro. => short-only ORB
~ +$5.4k / 1.5yr on ~1 micro (~$3.6k/yr), SCALABLE to more contracts.

VERDICT: short-only NY-open ORB shows a REAL positive edge (first strategy that does).
BUT max DD ~$3,480 would BUST a tight funded trailing-DD (~$2-2.5k on a $50k combine)
at ~1 contract. The strategy has no fixed initial stop (trailing-only, avg hold ~11.8
bars ~3h) and no daily loss limit -- both need adding before any prop deployment.
TODO next: re-test short-only with (a) a fixed per-trade $ stop / tighter ATR, (b) a
daily loss limit, (c) confirm with modeled slippage, sized to the $ trailing-DD rule.

**ICT + order flow model (user directive 2026-12-10: "use ict and order flow"):**
Saved to `farm/pine/mnq_ict_nyopen.pine`. Encodes the ICT NY-AM killzone (09:30-11:00
ET) Judas-swing: liquidity SWEEP of the opening-range high -> DISPLACEMENT candle (range
> x*ATR = aggressive order flow) closing back inside (BOS) -> optional FVG (3-bar
imbalance) confirm. Stop above the swept high (the liquidity grab), target = 2R or
opposing liquidity (OR low). Fixed per-trade stop addresses the prop-DD problem.
Backtested on NASDAQ:QQQ proxy (scale-free: percent_of_equity 100, 0.01% comm):
- Strict (sweep+disp+FVG+BOS), 15m, both sides: 7 trades, PF 1.33, +$115, win 29%,
  DD 0.9%. All 7 were shorts; longs never triggered a profitable setup.
- Strict, 5m (only ~6mo data retained): 3 trades, PF 2.53, +$574 -- sample too tiny.
- Loose (sweep+disp, no FVG), 15m, SHORT-ONLY, 118 trades: PF 1.10, +$1,076 (+2.15%),
  win 30%, avg win/loss 2.61, max DD 6.5%, **Sharpe -0.03**.
VERDICT: the short-at-NY-open bias (ICT Judas swing) is PERSISTENTLY positive but WEAK
and FRAGILE. Tighter ICT filter -> higher PF but sample too small to trust (overfitting
smell); loosened to a trustworthy 118 trades it's only PF 1.10 / Sharpe ~0, which
realistic NY-open slippage likely erodes to breakeven. Longs never work. NOT robust
enough to confidently fund a tight trailing-DD with real money on backtest alone.

TWO HARD WALLS: (1) NO MNQ intraday data on this TV plan -- re-confirmed 2026-12-10:
CME_MINI:MNQ1! 15m returned 0 bars / $0 buy&hold (daily works). Needs CME Micro E-mini
data subscription on the TV account; the AI add-on only raised API call quota, not data
entitlement. QQQ proxy validates LOGIC only, not MNQ fills/slippage. (2) Backtests alone
can't settle an edge this fragile at intraday resolution.

**Next (RECOMMENDED): demo-first.** Infra is 100% ready and the ICT short model is the
best candidate. Responsible path: save Pine to TV -> user creates ONE webhook alert on
tradingview.com (MCP can't, needs their 2FA) -> run `farm/tradovate_webhook.py` against
Tradovate DEMO -> paper-trade live for a few weeks, watch real fills -> only then discuss
live sizing to the $ trailing-DD rule. Alternatives: (a) user enables CME intraday data
so we can backtest/walk-forward MNQ properly; (b) wire a strategy the user already trusts.

=== 2026-12-10 cont'd: "find an insanely good strategy" + "EOD prop firm payout in a month" ===

RSI-2 MEAN REVERSION (Connors) -- THE robust edge, found + validated:
Long only; buy when close > SMA200 (uptrend) AND RSI(2) < 10 (oversold dip); exit when
close > SMA5 or RSI bounce, max-hold 10 bars. Canonical params, NOT tuned. Daily bars.
- AMEX:SPY 1993-2026 (33yr, 264 trades): PF 2.41, win 75.8%, maxDD 17.1%, +340%.
- NASDAQ:QQQ 1999-2026 (27yr, 214 trades): PF 2.07, win 70.0%, maxDD 20.9%, +210%.
- QQQ OUT-OF-SAMPLE 2016-2026 only (92 trades): PF 2.07, win 66%, maxDD 11.2%, +54%.
=> Genuinely robust across 2 instruments, 3 decades, and a held-out recent window.
Rationale: short-term panic dips inside a long uptrend snap back. REAL edge.
Saved to farm/pine/rsi2_meanrev_daily.pine.
CAVEATS: trades only ~8x/yr (in cash ~90% of time); raw return trails buy&hold; no hard
stop so tail risk = buying a dip that becomes a crash (largest SPY loss ~$19k). Strength
is risk-adjusted QUALITY + high win rate, not raw return. Leverage (futures) on this edge
is the honest way to raise return -- NOT curve-fitting.

THE EOD-PROP CONFLICT (key strategic finding): RSI-2 HOLDS 4-5 DAYS THROUGH THE CLOSE, so
it is DISQUALIFIED by any prop rule requiring flat-by-EOD / no overnight (near-universal
for funded futures). Tried to port it intraday to satisfy EOD:
- INTRADAY RSI-2 MR, QQQ 15m, flat-by-EOD, 542 trades: PF 0.88, win 59%, Sharpe -0.42,
  -8.9%. LOSING. Structural, not fixable: intraday reversions are too small to beat
  cost + stop asymmetry (avg win $102 < avg loss $168). MR needs multi-day holds.
=> Saved nothing; dead end by design.

HONEST SYNTHESIS for EOD-prop + 1-month payout:
- Robust edges (RSI-2) REQUIRE overnight -> incompatible with EOD-flat prop.
- Intraday/flat-by-EOD edges found are WEAK/STREAKY: short-only NY-open ORB PF 1.46
  (best, but 31% win = losing streaks threaten trailing-DD), ICT short PF 1.1-1.33,
  intraday MR losing. None is safe to bet a funded account + fee on under a 1-month clock.
- A 1-month prop payout is a VARIANCE bet, not a backtest deliverable. Do not fake it.
- ORB does ONE trade/day -> daily loss is naturally capped at one stop (prop-friendly on
  the DAILY limit); streakiness hits the TRAILING DD instead. Sizing to hit ~$3k target
  in ~20 trades forces ~3-4 micros, which pushes one stop toward the daily limit = tight.
- Least-bad EOD-prop path: harden short-only ORB (fixed stop + daily-loss-limit gate),
  tiny size, demo-first, accept it is probabilistic. Safer alt if OWN capital (not prop):
  deploy RSI-2 overnight edge (farm/pine/rsi2_meanrev_daily.pine) -- far more robust.
- Data wall persists: MNQ intraday AND (as of this run) MNQ daily both returned 0 bars;
  QQQ/SPY proxies only. No slippage modeled -> real intraday results will be WORSE.

=== 2026-12-10 cont'd: target account = MyFundedFutures (MFFU) BUILDER 25K ===
Verified rules (web, Dec 2026 — confirm on help.myfundedfutures.com before buying):
- Account $25k; eval profit target $1,500; MAX LOSS $1,000 END-OF-DAY TRAILING (moves only
  at close, locks once +$100); min 1 trading day; daily loss $600 SOFT PAUSE (official page;
  a "Legacy No DLL" variant has none); no consistency rule on Builder; funded after 5th sim
  payout, 80/20, daily payouts. Cost ~$105/mo.
- FLAT BY 4:10pm ET REQUIRED (auto-liquidation at 16:10; no holding through the daily close;
  half-day holidays have NO auto-close -> flatten manually). => intraday only. RSI-2 OUT.
Design implication: forgiving = EOD drawdown (intraday swings don't count) + $600 soft pause
+ modest ~$75/day target. TIGHT = the $1,000 trailing DD.
Hardened ORB attempt (short, ONE/day, FIXED 1xATR stop + 2xATR target, flat 15:55, QQQ 15m,
104 trades): PF 0.93, -$360, win 28%, DD 5.9%. LOSING. Fixed stop+target KILLS the edge --
the ORB short only works via the TRAILING stop that lets rare winners run (avg win/loss 3.2),
which makes equity LUMPY.
DECISIVE DD-FIT MATH: the working ORB-short-trailing had max DD ~$3,480 at ~1.2 micro-equiv
=> ~$2,900 per 1 MNQ micro. The MFFU 25k limit is $1,000. Even at the MINIMUM size (1 micro)
the edge's natural drawdown is ~3x the limit -> it CANNOT be sized to fit the 25k trailing DD.
HONEST VERDICT: no intraday, flat-by-close edge found today fits the MFFU Builder 25k $1,000
trailing DD at a pass-in-a-month confidence. Lumpy edge (ORB) busts the DD at min size;
smooth variants (fixed-stop ORB, intraday MR) lose. Constructive options for the user:
(1) bigger Builder (100k ~$3,000 DD) fits the ORB short at 1 micro far better;
(2) use the ORB alerts as a DISCRETIONARY assist, not full auto, with tight manual risk;
(3) paper-trade the trailing ORB short on Tradovate DEMO first (free) before spending the
$105 eval; (4) accept a 1-month payout is unlikely and build for the longer run.
Do NOT burn more proxy backtests reshaping the ORB -- that is curve-fitting; the edge/DD
mismatch is structural.

=== 2026-12-10 cont'd: live futures room-to-limit for Jarvis (READ-ONLY) ===
Added farm/mffu_risk.py — a READ-ONLY monitor. It reads the Tradovate cashBalance
snapshot (equity = totalCashValue + openPnL), computes room to each MFFU 25k limit, and
writes farm/state/tradovate_live.json (gitignored; a .sample.json is committed). It NEVER
trades and NEVER touches the kill switch. The bridge's `serve` auto-starts it when creds
are present (opt out FP_FUT_POLL=0, cadence FP_FUT_INTERVAL); also `tradovate_webhook.py
poll` or `mffu_risk.py poll` standalone, and `mffu_risk.py once --equity N` for offline test.
Rule numbers are env-overridable (FP_FUT_MAXLOSS/LOCK/DAILY/TARGET/START) because MFFU
variants differ — Jarvis prints them as assumptions + "confirm on your dashboard".
SAFETY CHOICE: the EOD trailing floor is trailed off the HIGHEST equity observed and is
anchored to the starting balance (peak >= start), so it can only sit HIGHER (less room
shown) than MFFU's true EOD floor, never lower — the tool never overstates room. Caught+
fixed a seeding bug where starting the monitor mid-drawdown anchored peak to the first
observed equity (floor too low / room overstated); peak is now max(start, equity).
Jarvis reader (knowledge.live_risk/live_risk_text) now prefers tradovate_live.json real
numbers, falls back to tradovate_plan.json preview, then to "no live account yet".
mffu_risk selftest 17/17; bridge selftest OK; jarvis selftest 13/13.
