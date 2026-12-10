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

**Next:** harden short-only ORB for the funded-account DD rule (fixed stop + daily
loss limit + slippage), then: save Pine to TV -> user creates the webhook alert ->
run the bridge on demo -> watch the first fills -> only then discuss live.
