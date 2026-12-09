# kalshi-sports-bot

De-vig sports betting bot (reconstructed skeleton). Compares the Kalshi price of a
sports market to the no-vig consensus implied by real sportsbooks (The Odds API) and
trades the gap. **Paper by default.** See `docs/memory/kalshi-sports-bot.md` for the
strategy rationale and the verified Kalshi v2 API corrections.

## Run

```bash
python cli.py health                 # config + key presence + a public Kalshi ping
python cli.py scan                   # compute edges now (needs ODDS_API_KEY for real edges)
python cli.py scan --demo            # synthetic consensus, for wiring tests only
python cli.py run --mode paper       # scan + record paper orders to the ledger
python cli.py settle                 # fetch results, score the paper ledger
python cli.py measure                # realized edge / P&L / ROI / Brier (guarded)
python cli.py orders                 # show the paper ledger
python cli.py farm --port 8060       # read-only /api/kalshi feed for the 3D farm
python cli.py kill | resume          # trip / clear runtime/TRADING_HALTED
```

## Keys (optional; credential-gated, no-op without them)

Put these in a `.env` you source, or export them:

| Var | For |
|---|---|
| `ODDS_API_KEY` | The Odds API (book consensus). Without it, `scan` reports markets but computes no edge — it never invents one. |
| `KALSHI_ACCESS_KEY` + `KALSHI_PRIVATE_KEY_PATH` | Kalshi authenticated calls (live orders). Signing needs `pip install cryptography`. |
| `LIVE_TRADING_ENABLED=true` | Required, together with `--mode live` and a clear kill switch, before any live order. |

## Config

`config.yaml` — mode, edge thresholds, and the sports list (4 enabled). Loaded with
PyYAML if present, else a small built-in parser. The sports **series tickers are
best-guess** — run `discover` / `markets --series <TICKER>` on your account to confirm
which resolve, then extend the config.

## Safety

Paper default; a live order needs `--mode live` **and** `LIVE_TRADING_ENABLED=true`
**and** the kill switch clear **and** real keys — any one missing and nothing is sent.
The feed server binds `127.0.0.1` with a Host-header guard.
