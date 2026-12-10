"""Jarvis domain knowledge: a rich farm brief + a deterministic intent router.

This is what makes the OFFLINE brain genuinely useful (no Claude key needed) and what
gives the CLAUDE brain real expertise about THIS farm. Every fact here is honest and
sourced from the farm's own backtests/research (docs/memory/). Jarvis ANSWERS; it never
acts — control stays in control.py.
"""
import json
import os

COMPONENTS = {
    "executor": "Topstep/prop futures executor + 3D farm + Foreman (:8790).",
    "crypto_dock": "Crypto marina dashboard + bots (:8050).",
    "kalshi": "Kalshi sports/event bot (:8060).",
    "desk": "Command-center desk (:8799).",
    "crypto": "My Funded Perpetuals (MFP) perps bot — paper by default, risk-gated.",
}

STRATEGIES = [
    ("RSI-2 mean reversion (daily swing)",
     "Buy deep RSI(2) dips above the 200-day MA, exit on the bounce. ROBUST — PF 2.0-2.4, "
     "66-76% win across SPY/QQQ over 27-33yr including out-of-sample. BUT it holds 4-5 days "
     "OVERNIGHT, so flat-by-close prop rules (MFFU) disqualify it. Own-account only."),
    ("NY-open ORB short (intraday)",
     "Short the opening-range break in a downtrend with an ATR trailing stop, one trade/day, "
     "flat by close. Best INTRADAY edge — PF ~1.46 on the QQQ proxy. BUT lumpy (31% win, rare "
     "big winners) -> ~$2,900 drawdown per contract, larger than the MFFU 25K $1,000 limit "
     "even at 1 micro. Demo first; this is the current deploy candidate."),
    ("ICT NY-open (order flow)",
     "Liquidity sweep + displacement + fair-value-gap Judas swing. Short bias is real but "
     "WEAK/fragile (PF 1.1-1.33, Sharpe ~0). Not deployable alone."),
    ("Intraday RSI-2 (ported to 15m)",
     "Tested and REJECTED — PF 0.88, losing. Mean reversion needs multi-day holds; it does "
     "not survive intraday after costs."),
]

ACCOUNTS = {
    "mffu25k": (
        "MyFundedFutures Builder 25K (futures): target +$1,500; max loss $1,000 END-OF-DAY "
        "trailing (locks once +$100); $600 soft daily pause; 1 minimum day; FLAT BY 4:10pm ET "
        "(no overnight). Automated trading is allowed (no HFT; the ORB is 1 trade/day). Honest "
        "odds of a one-month pass are LOW: the $1,000 trailing DD is tight for the only "
        "intraday edge we have. Plan: demo the ORB short first, size minimally, keep oversight."),
    "mfp": (
        "My Funded Perpetuals (crypto perps): the bot enforces a 5% static floor (flatten+halt), "
        "a 2.5% daily stop (pause), and a +10% target (payout-ready), tracked across the loop. "
        "Paper by default; live needs a real key AND --live --i-understand."),
}

GLOSSARY = {
    "rsi-2": "RSI on a 2-period lookback — a very fast oscillator; below 10 = short-term oversold.",
    "orb": "Opening-Range Breakout — trade the break of the first 30 minutes' high/low.",
    "ict": "Inner Circle Trader concepts — liquidity sweeps, displacement, fair-value gaps.",
    "judas swing": "A fake move at the open that sweeps liquidity, then reverses — the ICT short.",
    "fvg": "Fair Value Gap — a 3-candle price imbalance that price often revisits.",
    "eod drawdown": "A max-loss line that updates only at the daily close, not intraday — forgiving.",
    "trailing drawdown": "A max-loss line that trails your peak; breach it and the account fails.",
}

SAFETY = ("Safety model: Jarvis answers, it never acts. Control (halt/resume/start/stop) is "
          "CLI-only and deterministic. Bots are paper/demo by default; live is double-gated, "
          "and the kill switch (runtime/TRADING_HALTED) flattens and halts everything.")

DEPLOY = (
    "Deploy the ORB short on DEMO (free) before any eval:\n"
    "  1. Save farm/pine/mnq_ny_open_orb.pine to TradingView; run it on CME_MINI:MNQ1!.\n"
    "  2. On tradingview.com create ONE alert on the strategy, Webhook URL = your tunnel to\n"
    "     the bridge, Message = {{strategy.order.alert_message}} (MCP can't make webhook alerts).\n"
    "  3. Run farm/tradovate_webhook.py with TV_WEBHOOK_SECRET + Tradovate DEMO creds,\n"
    "     TRADOVATE_ENV=demo, TRADOVATE_MAX_CONTRACTS=1.\n"
    "  4. Watch real fills for a couple of weeks. Live is a separate, deliberate step.\n"
    "See farm/DEPLOY_MFFU25K.md for the full runbook."
)


def _read_json(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def live_risk(cfg):
    """Live per-account risk numbers read from farm state. Honest: omit what's unknown."""
    acc = {}
    crypto = cfg.components.get("crypto") if getattr(cfg, "components", None) else None
    state_dir = None
    if crypto and getattr(crypto, "state_file", None):
        state_dir = os.path.dirname(crypto.state_file)
    elif crypto and getattr(crypto, "cwd", None):
        state_dir = os.path.join(crypto.cwd, "state")
    live = _read_json(os.path.join(state_dir, "mfp_live.json")) if state_dir else None
    if live and isinstance(live.get("risk"), dict):
        r = live["risk"]
        e, df = r.get("equity"), r.get("daily_floor")
        fl, tl = r.get("floor_level"), r.get("target_level")
        acc["perps"] = {
            "status": live.get("status"), "equity": e, "pnl": r.get("pnl"),
            "day_pnl": r.get("day_pnl"), "updated": live.get("updated"),
            "room_to_daily_stop": round(e - df, 2) if e is not None and df is not None else None,
            "room_to_floor": round(e - fl, 2) if e is not None and fl is not None else None,
            "room_to_target": round(tl - e, 2) if e is not None and tl is not None else None,
        }
    elif live:
        acc["perps"] = {"status": live.get("status"), "note": "running; no risk block yet"}
    farm_state = os.path.join(getattr(cfg, "farm_root", "."), "farm", "state")
    flive = _read_json(os.path.join(farm_state, "tradovate_live.json"))
    if flive and isinstance(flive.get("risk"), dict):
        r = flive["risk"]
        e, df = r.get("equity"), r.get("daily_floor")
        fl, tl = r.get("floor_level"), r.get("target_level")
        acc["futures"] = {
            "status": flive.get("status"), "equity": e, "pnl": r.get("pnl"),
            "day_pnl": r.get("day_pnl"), "action": r.get("action"), "updated": flive.get("updated"),
            "room_to_daily_stop": round(e - df, 2) if e is not None and df is not None else None,
            "room_to_floor": round(e - fl, 2) if e is not None and fl is not None else None,
            "room_to_target": round(tl - e, 2) if e is not None and tl is not None else None,
        }
    elif flive:
        acc["futures"] = {"status": flive.get("status"),
                          "note": flive.get("note") or "monitor running; no equity yet"}
    else:
        fplan = _read_json(os.path.join(farm_state, "tradovate_plan.json"))
        if fplan:
            acc["futures"] = {"status": fplan.get("status"),
                              "note": "plan preview only (no live equity feed yet)"}
    return acc


def live_risk_text(cfg):
    """Human-readable live risk with distances to each limit. Never invents numbers."""
    acc = live_risk(cfg)
    lines = ["Live account risk (real numbers from farm state):"]
    p = acc.get("perps")
    if p and "room_to_daily_stop" in p and p.get("equity") is not None:
        lines.append(
            f"- Perps (MFP) [{p['status']}]: equity ${p['equity']:,.0f}, P&L {p['pnl']:+.0f}, "
            f"today {p['day_pnl']:+.0f}. Room to the 2.5% daily stop ${p['room_to_daily_stop']:,.0f}; "
            f"to the 5% floor ${p['room_to_floor']:,.0f}; to the +10% target ${p['room_to_target']:,.0f} "
            f"(as of {p.get('updated')}).")
    elif p:
        lines.append(f"- Perps (MFP) [{p.get('status')}]: {p.get('note')}")
    else:
        lines.append("- Perps (MFP): not running / no state yet — start it with "
                     "`python mfp_bot.py paper` (or via the farm).")
    f = acc.get("futures")
    rules = "Rules: $600 daily pause, $1,000 EOD trailing DD, +$1,500 target (see farm/DEPLOY_MFFU25K.md)."
    if f and f.get("room_to_daily_stop") is not None and f.get("equity") is not None:
        lines.append(
            f"- Futures (MFFU 25K) [{f['status']}]: equity ${f['equity']:,.0f}, P&L {f['pnl']:+.0f}, "
            f"today {f['day_pnl']:+.0f}. Room to the $600 daily pause ${f['room_to_daily_stop']:,.0f}; "
            f"to the EOD trailing floor ${f['room_to_floor']:,.0f}; to the +$1,500 target "
            f"${f['room_to_target']:,.0f} (as of {f.get('updated')}). "
            "Floor is trailed off peak equity, capped at +$100 — confirm on your MFFU dashboard.")
    elif f:
        st = f.get("status")
        note = (f"[{st}] " if st else "") + (f.get("note") or "") + ". "
        lines.append(f"- Futures (MFFU 25K): {note}{rules}")
    else:
        lines.append(f"- Futures (MFFU 25K): no live account connected yet (demo not running). {rules}")
    return "\n".join(lines)


def farm_brief(cfg, status_text):
    """Rich context string for the Claude brain: live status + live risk + curated knowledge."""
    out = ["== LIVE STATUS ==", status_text, "", "== LIVE ACCOUNT RISK ==",
           live_risk_text(cfg), "", "== COMPONENTS =="]
    out += [f"- {k}: {v}" for k, v in COMPONENTS.items()]
    out += ["", "== FUNDED ACCOUNTS =="] + [f"- {v}" for v in ACCOUNTS.values()]
    out += ["", "== STRATEGIES (honest, backtested) =="]
    out += [f"- {name}: {desc}" for name, desc in STRATEGIES]
    out += ["", SAFETY]
    return "\n".join(out)


def _help():
    return ("I'm Jarvis — the brain of your prop farm. I can tell you, from real data:\n"
            "  • farm status / what's up / what's halted\n"
            "  • payouts and balances\n"
            "  • any component (executor, crypto/perps, kalshi, desk)\n"
            "  • risk & drawdown rules (MFFU 25K futures, MFP perps) and whether you're safe\n"
            "  • the strategies and their HONEST backtested edges — and which to trade\n"
            "  • how to deploy the ORB short to demo\n"
            "  • plain-English definitions (RSI-2, ORB, ICT, Judas swing, FVG, EOD drawdown)\n"
            "Ask away. I answer; I don't trade or trip kill switches from here.")


def _strategies():
    lines = ["Strategies, honestly:"]
    for name, desc in STRATEGIES:
        lines.append(f"\n• {name}\n  {desc}")
    lines.append("\nBottom line: RSI-2 is the strongest edge but needs overnight holds; for a "
                 "flat-by-close prop account the ORB short is the candidate, demo-first.")
    return "\n".join(lines)


def _risk(cfg, status_text):
    return (f"{live_risk_text(cfg)}\n\nRules:\n• {ACCOUNTS['mffu25k']}\n\n"
            f"• {ACCOUNTS['mfp']}\n\n{SAFETY}")


def smart_answer(cfg, text, status_text):
    """Deterministic intent router — the offline brain. Returns a plain-text answer."""
    low = (text or "").lower()

    def has(*words):
        return any(w in low for w in words)

    if has("what can you do", "help", "capabilit", "commands", "who are you", "what are you"):
        return _help()

    # glossary ("explain X", "what is X")
    if has("explain", "what is", "what's a", "define", "meaning of"):
        for term, defn in GLOSSARY.items():
            if term in low:
                return f"{term.upper()} — {defn}"

    if has("strateg", "edge", "what should i trade", "best trade", "which strategy",
           "backtest", "what to trade", "most profitable", "insanely good"):
        return _strategies()

    if has("risk", "drawdown", "draw down", "safe", "floor", "daily loss", "limit",
           "blow", "rules", "target", "trailing", "how close", "how much room", "room left",
           "left today", "near my", "where am i", "my pnl", "my p&l", "daily limit",
           "how am i doing", "close to"):
        return _risk(cfg, status_text)

    if has("deploy", "go live", "how do i", "set up", "setup", "webhook", "bridge",
           "start trading", "run it live"):
        return DEPLOY

    if has("25k", "mffu", "builder", "futures", "tradovate", "mnq", "topstep"):
        return ACCOUNTS["mffu25k"] + "\n\n" + status_text

    if has("perp", "mfp", "perpetual", "crypto bot", "coinbase", "btc", "eth"):
        return ACCOUNTS["mfp"] + "\n\n" + status_text

    for comp in COMPONENTS:
        if comp in low or comp.replace("_", " ") in low:
            return f"{comp} — {COMPONENTS[comp]}\n\n{status_text}"

    # default: live status (covers status / payouts / up-down / balance)
    return status_text
