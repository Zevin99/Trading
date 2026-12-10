# Deploy runbook — NY-open ORB short → MFFU Builder 25K (DEMO first)

**What this is:** the one intraday edge we have (NY-open opening-range-breakout **short**,
`farm/pine/mnq_ny_open_orb.pine`) wired through the TradingView → Tradovate bridge
(`farm/tradovate_webhook.py`) to a **MyFundedFutures Builder 25K** account.

## Read this first — the honest odds
- Edge (QQQ proxy, no CME intraday data on our TV plan): short-only **PF ~1.46**, 31% win,
  the profit comes from an ATR **trailing** stop letting rare winners run.
- That makes equity **lumpy**: historical drawdown ~**$2,900 per contract**.
- MFFU Builder 25K max loss is **$1,000 end-of-day trailing**. So even at the minimum **1
  micro**, the strategy's natural drawdown is ~3× the limit. **A one-month pass is a long
  shot.** We demo it to see real fills/slippage and decide with eyes open — we do not bet
  the eval fee on a hope.

## Account rules we build to (confirm on help.myfundedfutures.com)
- Target +$1,500 · max loss **$1,000 EOD trailing** (locks at +$100) · **$600 soft daily
  pause** · 1 minimum day · **flat by 4:10pm ET** (no overnight; the Pine flattens ~15:45–16:00).
- **Automated trading is allowed** (policy updated 2025) — **no HFT** (our bot = 1 trade/day,
  nowhere near the ~200/day line) and the bot must not exploit sim fills (a market-structure
  ORB doesn't). Keep **active oversight** while it runs. Verify the Fair Play page before live.

## Secrets (LOCAL ONLY — never in chat or git)
`farm/tradovate_creds.json` (gitignored) for the **demo** account, plus a webhook secret:
```
export TV_WEBHOOK_SECRET="<a long random string you choose>"
export TRADOVATE_CREDS_FILE="$PWD/farm/tradovate_creds.json"
export TRADOVATE_ENV="demo"          # demo until proven; live is a separate step
export TRADOVATE_MAX_CONTRACTS="1"   # hard clamp — the bridge refuses larger
```

## Steps
1. **TradingView:** add `farm/pine/mnq_ny_open_orb.pine` as a strategy, chart
   `CME_MINI:MNQ1!`, 15m. Set the **Webhook secret** input to your `TV_WEBHOOK_SECRET`.
   Leave `Allow longs` off / `Allow shorts` on (defaults). `Contracts (live)` = 1.
2. **Alert (you must do this — MCP can't make webhook alerts):** create ONE alert on the
   strategy → condition = the strategy, "Order fills and alert() calls", Webhook URL =
   your public tunnel to the bridge, Message = `{{strategy.order.alert_message}}`.
3. **Run the bridge** (on your machine, demo creds loaded):
   ```
   python farm/tradovate_webhook.py serve
   ```
   It verifies the secret, clamps to 1 contract, treats each alert as a position target,
   and honors the kill switch.
4. **Watch.** Confirm the first entries/exits fill on the Tradovate **demo** as expected.
   Compare to the backtest. Let it run a couple of weeks of NY opens.
5. **Kill switch:** `touch runtime/TRADING_HALTED` → the bridge flattens/stops. Remove the
   file to resume.

## Going live on the eval (only after demo looks right)
- Point `TRADOVATE_CREDS_FILE` at the **MFFU** account's Tradovate credentials.
- `export TRADOVATE_ENV="live"` **and** `export TV_ALLOW_LIVE="1"` (double-lock; the bridge
  refuses live without both).
- Keep `TRADOVATE_MAX_CONTRACTS=1`. Watch it live. Stop if it approaches the $600 daily
  pause or draws toward the $1,000 trailing line.
