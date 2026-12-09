"""Engine: scan for de-vig edges, record paper orders, settle, and measure realized edge.

Paper by default. A live order requires ALL of: mode == 'live', env
LIVE_TRADING_ENABLED == 'true', the kill switch clear, and real Kalshi keys. Any one
missing -> no live order. The paper ledger is a SQLite file in runtime/.

Honesty: with no ODDS_API_KEY there is no consensus, so no edge is invented — scan just
reports the markets it saw. `--demo` uses a clearly-labelled synthetic consensus for
wiring tests only.
"""
import json
import os
import random
import sqlite3
import time

from . import config, odds
from .kalshi_client import KalshiClient, KalshiError

HERE = config.HERE
RUNTIME = os.path.join(HERE, "runtime")
HALT_FILE = os.path.join(RUNTIME, "TRADING_HALTED")
LEDGER = os.path.join(RUNTIME, "ledger.db")
LAST_SCAN = os.path.join(RUNTIME, "last_scan.json")


def ensure():
    os.makedirs(RUNTIME, exist_ok=True)
    conn = sqlite3.connect(LEDGER)
    conn.execute("""CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, sport TEXT, ticker TEXT, team TEXT,
        side TEXT, kalshi_price REAL, consensus REAL, edge REAL, stake REAL, count INTEGER,
        mode TEXT, status TEXT, result TEXT, pnl REAL)""")
    conn.commit()
    return conn


def halted():
    return os.path.exists(HALT_FILE)


def kill():
    os.makedirs(RUNTIME, exist_ok=True)
    with open(HALT_FILE, "w") as fh:
        fh.write(f"HALTED {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    return "kill switch SET (runtime/TRADING_HALTED)"


def resume():
    if os.path.exists(HALT_FILE):
        os.remove(HALT_FILE)
        return "kill switch CLEARED"
    return "already clear"


def _demo_consensus(markets):
    rng = random.Random(42)
    return {m["ticker"]: round(rng.uniform(0.35, 0.75), 4) for m in markets}


def scan(cfg, demo=False):
    snap = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "demo": demo, "sports": []}
    client = KalshiClient(cfg)
    min_edge = config.env(cfg, "edge.min_edge", 0.04)
    max_price = config.env(cfg, "edge.max_price", 0.95)
    for sp in config.enabled_sports(cfg):
        entry = {"key": sp["key"], "series": sp.get("series"), "markets_seen": 0,
                 "edges": [], "state": "idle", "note": ""}
        try:
            resp = client.markets(series_ticker=sp.get("series"))
            mkts = resp.get("markets", []) if isinstance(resp, dict) else []
        except KalshiError as exc:
            entry["note"] = f"kalshi unreachable: {exc}"
            snap["sports"].append(entry); continue
        entry["markets_seen"] = len(mkts)
        cons = _demo_consensus(mkts) if demo else None
        if not demo:
            real = odds.consensus(sp["key"], cfg)
            if real is None:
                entry["note"] = "no ODDS_API_KEY / no book data -> edge not computed"
                entry["state"] = "scanning" if mkts else "idle"
                snap["sports"].append(entry); continue
            cons = _match_consensus(mkts, real)
        for m in mkts:
            yes = KalshiClient.dollars(m.get("yes_ask") or m.get("yes_ask_dollars"))
            prob = cons.get(m["ticker"]) if cons else None
            if yes is None or prob is None:
                continue
            edge = round(prob - yes, 4)
            if edge >= min_edge and yes <= max_price:
                entry["edges"].append({"ticker": m["ticker"], "yes_price": yes,
                                       "consensus": prob, "edge": edge,
                                       "title": m.get("yes_sub_title") or m.get("title")})
        entry["state"] = "edge" if entry["edges"] else ("scanning" if mkts else "idle")
        snap["sports"].append(entry)
    os.makedirs(RUNTIME, exist_ok=True)
    with open(LAST_SCAN, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=2)
    return snap


def _match_consensus(markets, real):
    """Best-effort: map each Kalshi market ticker to a consensus prob by team substring."""
    out = {}
    flat = {}
    for teams in real.values():
        flat.update(teams)
    for m in markets:
        title = (m.get("yes_sub_title") or m.get("title") or "").lower()
        for team, prob in flat.items():
            if team and team.lower() in title:
                out[m["ticker"]] = prob
                break
    return out


def run(cfg, mode="paper", demo=False):
    if halted():
        return {"status": "halted", "note": "runtime/TRADING_HALTED present"}
    snap = scan(cfg, demo=demo)
    conn = ensure()
    stake = config.env(cfg, "edge.stake", 10)
    live = mode == "live"
    live_ok = live and os.environ.get("LIVE_TRADING_ENABLED") == "true" and not halted()
    placed = []
    client = KalshiClient(cfg)
    for sp in snap["sports"]:
        for e in sp["edges"]:
            count = max(1, int(stake / max(0.01, e["yes_price"])))
            status, result = "paper", None
            if live:
                if not live_ok:
                    status = "refused_live_gate"
                else:
                    try:
                        client.place_order(e["ticker"], "bid", e["yes_price"], count)
                        status = "live_submitted"
                    except KalshiError as exc:
                        status = f"live_error:{exc}"
            conn.execute("INSERT INTO orders(ts,sport,ticker,team,side,kalshi_price,consensus,"
                         "edge,stake,count,mode,status,result,pnl) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (time.strftime("%Y-%m-%dT%H:%M:%S"), sp["key"], e["ticker"],
                          e.get("title"), "bid", e["yes_price"], e["consensus"], e["edge"],
                          stake, count, mode, status, None, None))
            placed.append({"ticker": e["ticker"], "edge": e["edge"], "status": status})
    conn.commit(); conn.close()
    return {"status": "ran", "mode": mode, "live_ok": live_ok, "placed": placed,
            "edges_found": sum(len(s["edges"]) for s in snap["sports"])}


def settle(cfg):
    conn = ensure()
    client = KalshiClient(cfg)
    rows = conn.execute("SELECT id,ticker,side,kalshi_price,count FROM orders "
                        "WHERE result IS NULL").fetchall()
    settled = 0
    for oid, ticker, side, price, count in rows:
        try:
            m = client.market(ticker).get("market", {})
        except KalshiError:
            continue
        res = m.get("result")  # 'yes' | 'no' | ''
        if res not in ("yes", "no"):
            continue
        won = (side == "bid" and res == "yes") or (side == "ask" and res == "no")
        pnl = round((1 - price) * count if won else -price * count, 2)
        conn.execute("UPDATE orders SET result=?,pnl=?,status='settled' WHERE id=?",
                     (res, pnl, oid))
        settled += 1
    conn.commit(); conn.close()
    return {"settled_now": settled}


def measure(cfg):
    conn = ensure()
    rows = conn.execute("SELECT kalshi_price,consensus,edge,count,result,pnl FROM orders "
                        "WHERE result IN ('yes','no')").fetchall()
    conn.close()
    n = len(rows)
    guard = config.env(cfg, "measure.min_settled", 10)
    if n < guard:
        return {"settled": n, "note": f"forward-only guard: need >= {guard} settled to report"}
    pnl = sum(r[5] for r in rows)
    staked = sum(r[0] * r[3] for r in rows)
    wins = sum(1 for r in rows if r[5] > 0)
    # Brier / log-loss on the consensus probability vs realised yes-outcome
    import math
    brier = sum((r[1] - (1 if r[4] == "yes" else 0)) ** 2 for r in rows) / n
    ll = -sum(math.log(max(1e-6, r[1] if r[4] == "yes" else 1 - r[1])) for r in rows) / n
    return {"settled": n, "win_rate": round(wins / n, 3), "net_pnl": round(pnl, 2),
            "roi": round(pnl / staked, 4) if staked else None,
            "avg_edge": round(sum(r[2] for r in rows) / n, 4),
            "brier": round(brier, 4), "log_loss": round(ll, 4)}


def farm_snapshot(cfg):
    snap = {}
    if os.path.exists(LAST_SCAN):
        with open(LAST_SCAN, encoding="utf-8") as fh:
            snap = json.load(fh)
    conn = ensure()
    open_pos = conn.execute("SELECT sport,COUNT(*) FROM orders WHERE result IS NULL "
                            "GROUP BY sport").fetchall()
    conn.close()
    openmap = dict(open_pos)
    sports = []
    for sp in snap.get("sports", config.enabled_sports(cfg)):
        key = sp["key"]
        state = sp.get("state", "idle")
        if openmap.get(key):
            state = "live"
        sports.append({"key": key, "state": state,
                       "markets_seen": sp.get("markets_seen", 0),
                       "edges": len(sp.get("edges", []))})
    return {"generated_at": snap.get("generated_at"), "halted": halted(), "sports": sports}
