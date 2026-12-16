#!/usr/bin/env python3
"""Learn from the mistakes that ARE mistakes.

A losing trade is not a mistake. A rule that wins N% of the time pays for those wins with the losses, and if one trade's
result does not predict the next (it did not for the strategy tested before the 2026-12 reset: correlation -0.09), there is
nothing in a single loss to learn from. Every policy tested that reacted to one loss made the strategy worse.

These things ARE mistakes, with a right answer, and this file finds them:
  1. RULE BREAKS      - the trade differs from what the rule said: wrong time, wrong size, stop moved, exit missed,
                        a signal skipped, a trade taken with no signal.
  2. COST DRIFT       - fills are consistently worse than the 0.25 pt + $1.24 the backtest assumes. Real and fixable.
  3. EDGE DECAY       - live results fall outside what the backtest distribution can explain. Not a single-trade signal;
                        a sequential test over many trades that says "stop, this is no longer the strategy you tested".

Usage:  python daybot/postmortem.py trades.json        (see SCHEMA below)
        python daybot/postmortem.py --selftest
"""
import json, math, os, sys

SCHEMA = """Each trade is one object. 'planned' is what the rule said; 'actual' is what happened.
  {"date": "2026-12-11",
   "planned": {"entry_time": "10:25", "entry": 26189.50, "stop": 26064.50, "size": 1, "exit_time": "15:55"},
   "actual":  {"entry_time": "10:25", "entry": 26190.25, "stop": 26064.50, "size": 1, "exit_time": "15:55",
               "exit": 26316.25, "pnl_usd": 251.76}}
A day the rule said to trade but you did not: give 'planned' and set "actual": null.
A day you traded with no signal: set "planned": null."""

SLIP_PTS = 0.25          # modelled slippage per side
FEE_RT = 1.24            # modelled commission per round turn, 1 micro
PT_USD = 2.0             # MNQ dollars per point
# Set these from YOUR strategy's backtest before the edge-decay test means anything:
# BT_MEAN = mean $ per trade, BT_SD = standard deviation of $ per trade, both at the size you will trade.
BT_MEAN, BT_SD = None, None      # unset after the 2026-12 strategy reset


def _mins(hhmm):
    try:
        h, m = str(hhmm).split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None


def rule_breaks(t):
    """Deviations between what the rule said and what happened. Each one has a concrete fix."""
    out = []
    p, a = t.get("planned"), t.get("actual")
    if p and not a:
        out.append(("SKIPPED_SIGNAL", "the rule signalled and no trade was taken", "find out why: platform down, hesitation, or a missed alert"))
        return out
    if a and not p:
        out.append(("UNPLANNED_TRADE", "a trade with no signal behind it", "this is discretion leaking in - it is not the strategy"))
        return out
    if not p and not a:
        return out
    pe, ae = _mins(p.get("entry_time")), _mins(a.get("entry_time"))
    if pe is not None and ae is not None and ae > pe:
        out.append(("LATE_ENTRY", "entered %d min late" % (ae - pe), "automate the entry or set a bar-close alert"))
    if p.get("size") and a.get("size") and a["size"] != p["size"]:
        out.append(("WRONG_SIZE", "traded %s, the rule said %s" % (a["size"], p["size"]), "size is where accounts die - take it out of your hands"))
    if p.get("stop") and a.get("stop") and abs(a["stop"] - p["stop"]) > 0.26:
        worse = a["stop"] < p["stop"]
        out.append(("STOP_MOVED", "stop at %.2f, the rule said %.2f%s" % (a["stop"], p["stop"], " (widened)" if worse else ""),
                    "a widened stop is the single most common way a tested edge turns into a blown account"))
    px, ax = _mins(p.get("exit_time")), _mins(a.get("exit_time"))
    if px is not None and ax is not None and ax > px:
        out.append(("LATE_EXIT", "exited %d min late" % (ax - px), "the rule is flat at 15:55 - hold past it and you are trading something untested"))
    return out


def cost_drift(trades):
    """Compare actual entry fills with the modelled slippage. Assumes long entries (paying more than planned is worse)."""
    diffs = []
    for t in trades:
        p, a = t.get("planned"), t.get("actual")
        if not p or not a or p.get("entry") is None or a.get("entry") is None:
            continue
        diffs.append(a["entry"] - p["entry"])          # long: paying more than planned is positive = worse
    if not diffs:
        return None
    mean = sum(diffs) / len(diffs)
    return dict(n=len(diffs), mean_pts=mean, modelled=SLIP_PTS, excess_usd_per_trade=(mean - SLIP_PTS) * PT_USD,
                worse=mean > SLIP_PTS * 1.5)


def edge_decay(pnls, mean=BT_MEAN, sd=BT_SD):
    if mean is None or sd is None:
        return dict(n=len(pnls), total=sum(pnls), expected=float("nan"), z=float("nan"), trades_needed=-1,
                    verdict="BT_MEAN/BT_SD are unset - fill them in from your strategy's backtest first")
    """Is the live run worse than the backtest can explain? A z-test on the running total, not on any one trade.
    Returns the z-score and how many trades it would take before a verdict means anything."""
    n = len(pnls)
    if n == 0:
        return None
    tot = sum(pnls)
    exp = mean * n
    se = sd * math.sqrt(n)
    z = (tot - exp) / se if se else 0.0
    # trades needed for the backtest mean to be 2 standard errors clear of zero
    need = int(math.ceil((2 * sd / mean) ** 2)) if mean > 0 else 10 ** 9
    if n < 30:
        verdict = "too early to say anything (need ~%d trades before this test means much)" % need
    elif z < -2:
        verdict = "DEGRADED: worse than the backtest can explain. Stop and re-test before risking more."
    elif z < -1:
        verdict = "running below the backtest, but inside normal variance. Keep logging, change nothing."
    else:
        verdict = "within what the backtest predicts. Change nothing."
    return dict(n=n, total=tot, expected=exp, z=z, trades_needed=need, verdict=verdict)


def report(trades):
    print("Post-mortem over %d logged days\n" % len(trades))
    breaks = []
    for t in trades:
        for code, what, fix in rule_breaks(t):
            breaks.append((t.get("date", "?"), code, what, fix))
    print("1. RULE BREAKS  (real mistakes, each with a fix)")
    if not breaks:
        print("   none - every trade matched the rule.\n")
    else:
        counts = {}
        for d, c, w, f in breaks:
            counts[c] = counts.get(c, 0) + 1
        for d, c, w, f in breaks:
            print("   %s  %-16s %s" % (d, c, w))
        print("\n   most frequent: %s" % ", ".join("%s x%d" % (k, v) for k, v in sorted(counts.items(), key=lambda x: -x[1])))
        seen = set()
        for d, c, w, f in breaks:
            if c not in seen:
                seen.add(c); print("   FIX %-16s %s" % (c, f))
        print()
    cd = cost_drift(trades)
    print("2. COST DRIFT")
    if not cd:
        print("   no fills to compare.\n")
    else:
        print("   %d fills, average %.2f pts worse than planned (model assumes %.2f)" % (cd["n"], cd["mean_pts"], cd["modelled"]))
        if cd["worse"]:
            share = ("" if not BT_MEAN else "  With a $%.0f edge that is %.0f%% of it gone."
                     % (BT_MEAN, 100 * cd["excess_usd_per_trade"] / BT_MEAN))
            print("   FIX costing an extra $%.2f per trade over the model.%s" % (cd["excess_usd_per_trade"], share))
            print("       Use limit orders at the trigger price, or re-run the backtest with the slippage you actually get.")
        else:
            print("   within the modelled cost. Nothing to fix.")
        print()
    pnls = [t["actual"]["pnl_usd"] for t in trades if t.get("actual") and t["actual"].get("pnl_usd") is not None]
    ed = edge_decay(pnls)
    print("3. EDGE DECAY")
    if not ed:
        print("   no completed trades yet.")
    else:
        if ed["trades_needed"] == -1:
            print("   %d trades, total $%.0f" % (ed["n"], ed["total"]))
        else:
            print("   %d trades, total $%.0f, backtest expected $%.0f, z = %+.2f" % (ed["n"], ed["total"], ed["expected"], ed["z"]))
        print("   %s" % ed["verdict"])
    print("\nNOT ANALYSED: individual losing trades. A rule with an edge still loses a large share of its trades by")
    print("design. Unless you have shown that one trade's result predicts the next, there is nothing in a single loss")
    print("to learn from, and reacting to one is how a working edge gets optimised away.")


def selftest():
    T = [
        {"date": "2026-12-01", "planned": {"entry_time": "10:25", "entry": 27446.00, "stop": 27321.00, "size": 1, "exit_time": "15:55"},
         "actual": {"entry_time": "10:25", "entry": 27446.25, "stop": 27321.00, "size": 1, "exit_time": "15:55", "exit": 27571.75, "pnl_usd": 250.26}},
        {"date": "2026-12-02", "planned": {"entry_time": "10:35", "entry": 27500.00, "stop": 27375.00, "size": 1, "exit_time": "15:55"},
         "actual": {"entry_time": "10:50", "entry": 27512.00, "stop": 27340.00, "size": 3, "exit_time": "16:20", "exit": 27400.00, "pnl_usd": -336.0}},
        {"date": "2026-12-03", "planned": {"entry_time": "11:05", "entry": 27600.00, "stop": 27475.00, "size": 1, "exit_time": "15:55"}, "actual": None},
        {"date": "2026-12-04", "planned": None,
         "actual": {"entry_time": "09:40", "entry": 27100.00, "stop": 27000.00, "size": 2, "exit_time": "15:55", "exit": 27050.0, "pnl_usd": -201.2}},
    ]
    report(T)
    print("\n--- expected: LATE_ENTRY, WRONG_SIZE, STOP_MOVED, LATE_EXIT on 12-02; SKIPPED_SIGNAL 12-03; UNPLANNED_TRADE 12-04 ---")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        report(json.load(open(sys.argv[1])))
    else:
        print(__doc__); print(SCHEMA)
