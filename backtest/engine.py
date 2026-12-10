"""A small, honest event-driven backtest engine.

A strategy produces a per-bar DIRECTION array (-1 short / 0 flat / +1 long), decided
using information up to and including that bar. The engine opens/closes at that bar's
CLOSE (matching the Pine `process_orders_on_close=true` runs) when the direction changes,
marks the open position to each close, and books costs. It reports net profit, profit
factor, max drawdown, win rate, average trade and a Sharpe estimate, plus the equity curve.

Sizing:
  contracts: fixed N contracts, dollar P&L = units * (px-entry) * mult   (e.g. MNQ mult=2)
  notional : fixed USD notional, units = usd/entry_px, mult=1            (crypto/stock)

Costs: per-unit commission (e.g. $/contract) and/or basis-points on traded notional, plus
optional slippage in bps applied to every fill. Nothing here is free unless you set it so.
"""
import math


def _fee(units, px, mult, fee_per_unit, fee_bps):
    return abs(units) * fee_per_unit + abs(units) * px * mult * (fee_bps / 1e4)


def run(df, direction, sizing, initial=25000.0, fee_per_unit=0.0, fee_bps=0.0, slippage_bps=0.0):
    closes = df["c"].astype("float64").tolist()
    idx = df.index
    mode = sizing.get("mode", "notional")
    mult = float(sizing.get("mult", 1.0))
    pos = 0.0        # signed units
    entry = 0.0
    realized = 0.0
    curve = []
    trade_pnls = []

    def units_for(direc, px):
        if direc == 0:
            return 0.0
        if mode == "contracts":
            return direc * float(sizing.get("n", 1))
        return direc * (float(sizing.get("usd", initial)) / px)  # notional

    for i in range(len(closes)):
        px = closes[i]
        d = int(direction[i])
        cur = 0 if pos == 0 else (1 if pos > 0 else -1)
        if d != cur:
            fill = px * (1 + slippage_bps / 1e4 * (1 if pos < 0 else -1)) if pos else px
            if pos != 0:  # close at a slippage-worsened price
                pnl = pos * (fill - entry) * mult
                realized += pnl - _fee(pos, fill, mult, fee_per_unit, fee_bps)
                trade_pnls.append(pnl)
                pos = 0.0
            if d != 0:  # open
                ofill = px * (1 + slippage_bps / 1e4 * (1 if d > 0 else -1))
                u = units_for(d, ofill)
                realized -= _fee(u, ofill, mult, fee_per_unit, fee_bps)
                pos, entry = u, ofill
        curve.append(initial + realized + pos * (px - entry) * mult)

    return _stats(initial, curve, trade_pnls, idx)


def _stats(initial, curve, trade_pnls, idx):
    if not curve:
        return {"error": "no bars"}
    net = curve[-1] - initial
    wins = [p for p in trade_pnls if p > 0]
    losses = [p for p in trade_pnls if p < 0]
    gross_win, gross_loss = sum(wins), -sum(losses)
    pf = (gross_win / gross_loss) if gross_loss > 0 else (float("inf") if gross_win > 0 else 0.0)
    peak = curve[0]
    max_dd = 0.0
    for e in curve:
        peak = max(peak, e)
        max_dd = max(max_dd, peak - e)
    # per-bar returns for a rough annualization-free Sharpe
    rets = [(curve[i] - curve[i - 1]) / initial for i in range(1, len(curve))]
    sharpe = 0.0
    if len(rets) > 2:
        m = sum(rets) / len(rets)
        sd = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))
        sharpe = (m / sd * math.sqrt(252)) if sd > 1e-12 else 0.0
    return {
        "net_profit": round(net, 2),
        "net_profit_pct": round(net / initial * 100, 2),
        "profit_factor": round(pf, 3) if pf != float("inf") else None,
        "max_drawdown": round(max_dd, 2),
        "max_drawdown_pct": round(max_dd / initial * 100, 2),
        "trades": len(trade_pnls),
        "win_rate_pct": round(len(wins) / len(trade_pnls) * 100, 1) if trade_pnls else 0.0,
        "avg_trade": round(sum(trade_pnls) / len(trade_pnls), 2) if trade_pnls else 0.0,
        "avg_win": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "sharpe_est": round(sharpe, 2),
        "start": round(initial, 2),
        "end_equity": round(curve[-1], 2),
        "bars": len(curve),
        "from": str(idx[0]), "to": str(idx[-1]),
        "equity_curve": curve,
    }
